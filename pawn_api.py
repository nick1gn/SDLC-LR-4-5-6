"""Pawnshop API (27 operations) from the exchanged laboratory assignment.
X-User-Id is an intentionally simplified *educational* identity scheme.
Never expose this scheme on a public production service.
"""
import os, re, time, uuid
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from db import (SessionLocal, Account, Category, PledgeItem, Transaction, TransactionItem,
                ItemStatus, TransactionStatus, uid)
from security import hash_password, check_password

router=APIRouter(prefix='/api/v1',tags=['Ломбард'])

def session():
    db=SessionLocal()
    try:yield db
    finally:db.close()

def fail(http, code, message, field=None):
    payload={'error':{'code':code,'message':message}}
    if field:payload['error']['details']=[{'field':field,'message':message}]
    raise HTTPException(http,detail=payload)

def body(request, allowed, required=()):
    if not isinstance(request,dict):fail(400,'VALIDATION_ERROR','Ожидается JSON объект')
    for key in request:
        if key not in allowed:fail(400,'VALIDATION_ERROR','Неизвестное поле',key)
    for key in required:
        if key not in request or request[key] is None:fail(400,'VALIDATION_ERROR','Обязательное поле',key)
    return request

def string(v,field,max_len=200):
    if not isinstance(v,str) or not v.strip() or len(v)>max_len:fail(400,'VALIDATION_ERROR','Некорректная строка',field)
    return v.strip()

def ident(v,field='id'):
    try:return str(uuid.UUID(str(v)))
    except (ValueError,TypeError):fail(400,'VALIDATION_ERROR','Неверный UUID',field)

def money(v,field,lo=Decimal('0.01'),hi=None):
    if isinstance(v,bool) or not isinstance(v,(int,float,Decimal)):fail(400,'VALIDATION_ERROR','Ожидается число',field)
    d=Decimal(str(v))
    if not d.is_finite() or d<lo or (hi is not None and d>hi) or d.as_tuple().exponent < -2:
        fail(400,'VALIDATION_ERROR','Число вне диапазона или более 2 знаков',field)
    return d

def get_account(request,db,roles=None):
    ident_value=request.headers.get('X-User-Id')
    if not ident_value:fail(401,'UNAUTHORIZED','Не выполнен вход')
    acc=db.get(Account,ident(ident_value,'X-User-Id'))
    if not acc or not acc.is_logged_in or acc.is_blocked:fail(401,'UNAUTHORIZED','Не выполнен вход')
    if roles and acc.role not in roles:fail(403,'FORBIDDEN','Недостаточно прав')
    return acc

def guest(request,db):
    value=request.headers.get('X-User-Id')
    if value:
        try:acc=db.get(Account,ident(value,'X-User-Id'))
        except HTTPException:return
        if acc and acc.is_logged_in:fail(403,'ALREADY_AUTHENTICATED','Уже выполнен вход')

def out(v):
    if isinstance(v,(datetime,date)):return v.isoformat()
    if isinstance(v,Decimal):return float(v)
    return v

def read(row, mapping):return {dest:out(getattr(row,src)) for dest,src in mapping.items()}
ACC={'id':'id','email':'email','fullName':'full_name','role':'role','emailConfirmed':'email_confirmed'}
CAT={'id':'id','name':'name','description':'description'}
PLEDGE={'id':'id','categoryId':'category_id','name':'name','description':'description','estimatedPrice':'estimated_price','weightGrams':'weight_grams','isAccepted':'is_accepted'}

def account_data(acc,extra=False):
    val=read(acc,ACC)
    if extra:val.update(isBlocked=acc.is_blocked,createdAt=out(acc.created_at))
    return val

def category_data(cat):return read(cat,CAT)
def pledge_data(row,db):
    result=read(row,PLEDGE); result['categoryName']=db.get(Category,row.category_id).name
    return result

def round2(v):return Decimal(v).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)

def transaction_data(row,db,full=False):
    items=db.query(TransactionItem).filter_by(transaction_id=row.id).all()
    appraisal=sum((it.unit_value*it.quantity for it in items),Decimal(0))
    loan=round2(appraisal*row.loan_ratio_percent/100)
    days=(row.return_date-row.issue_date).days
    repayment=round2(loan*(1+row.daily_rate_percent*Decimal(days)/100))
    percent=None
    if row.status_code=='ACTIVE' and items:
        statuses={s.code:s.redemption_percent for s in db.query(ItemStatus).all()}
        percent=int((Decimal(sum(statuses.get(it.status_code,0) for it in items))/len(items)).quantize(Decimal('1'),rounding=ROUND_HALF_UP))
    result={'id':row.id,'accountId':row.account_id,'statusCode':row.status_code,
      'statusTitle':db.get(TransactionStatus,row.status_code).title,'issueDate':out(row.issue_date),
      'returnDate':out(row.return_date),'loanRatioPercent':row.loan_ratio_percent,'dailyRatePercent':float(row.daily_rate_percent),
      'comment':row.comment,'completedAt':out(row.completed_at),'appraisalAmount':float(round2(appraisal)),
      'loanAmount':float(loan),'repaymentAmount':float(repayment),'redemptionPercent':percent,'createdAt':out(row.created_at)}
    if full:
        result['items']=[{
            'id':i.id,'transactionId':i.transaction_id,'pledgeItemId':i.pledge_item_id,
            'pledgeItemName':db.get(PledgeItem,i.pledge_item_id).name,
            'quantity':i.quantity,'unitValue':float(i.unit_value),
            'lineAmount':float(round2(i.unit_value*i.quantity)),
            'statusCode':i.status_code,
            'statusTitle':db.get(ItemStatus,i.status_code).title
        } for i in items]
    return result

def commit(db):
    try:db.commit()
    except IntegrityError:
        db.rollback();fail(409,'CONFLICT','Ограничение целостности БД нарушено')

def clean_email(x):
    v=string(x,'email',320).lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',v):fail(400,'VALIDATION_ERROR','Неверный email','email')
    return v

def clean_password(x):
    if not isinstance(x,str) or not 8<=len(x)<=128 or not any(c.isalpha() for c in x) or not any(c.isdigit() for c in x):fail(400,'VALIDATION_ERROR','Пароль: 8–128 символов, буква и цифра','password')
    return x

@router.post('/auth/register',status_code=201)
def register(data:dict,request:Request,db:Session=Depends(session)):
    guest(request,db);body(data,('email','password','fullName'),('email','password','fullName'))
    email=clean_email(data['email']);pwd=clean_password(data['password']);name=string(data['fullName'],'fullName')
    if db.query(Account).filter_by(email=email).first():fail(409,'EMAIL_ALREADY_EXISTS','Email уже существует')
    a=Account(email=email,password_hash=hash_password(pwd),full_name=name,role='USER');db.add(a);commit(db)
    return {'data':{'accountId':a.id,'email':a.email}}
@router.post('/auth/confirm-email')
def confirm(data:dict,request:Request,db:Session=Depends(session)):
    guest(request,db);body(data,('email',),('email',));a=db.query(Account).filter_by(email=clean_email(data['email'])).first()
    if not a:fail(404,'ACCOUNT_NOT_FOUND','Учётная запись не найдена')
    if a.email_confirmed:fail(409,'EMAIL_ALREADY_CONFIRMED','Email уже подтвержден')
    a.email_confirmed=True;commit(db);return {'data':{'emailConfirmed':True}}
@router.post('/auth/login')
def login(data:dict,request:Request,db:Session=Depends(session)):
    guest(request,db);body(data,('email','password'),('email','password'))
    a=db.query(Account).filter_by(email=clean_email(data['email'])).first()
    if not a or not isinstance(data['password'],str) or not check_password(data['password'],a.password_hash):fail(401,'INVALID_CREDENTIALS','Неверные учётные данные')
    if a.is_blocked:fail(403,'ACCOUNT_BLOCKED','Учётная запись заблокирована')
    if not a.email_confirmed:fail(403,'EMAIL_NOT_CONFIRMED','Email не подтверждён')
    a.is_logged_in=True;commit(db);return {'data':account_data(a)}
@router.post('/auth/password-reset')
def reset(data:dict,request:Request,db:Session=Depends(session)):
    guest(request,db);body(data,('email','newPassword'),('email','newPassword'))
    a=db.query(Account).filter_by(email=clean_email(data['email'])).first()
    if not a:fail(404,'ACCOUNT_NOT_FOUND','Учётная запись не найдена')
    if not a.email_confirmed:fail(403,'EMAIL_NOT_CONFIRMED','Email не подтверждён')
    a.password_hash=hash_password(clean_password(data['newPassword']));a.is_logged_in=False;commit(db)
    return {'data':{'passwordChanged':True}}
@router.post('/auth/logout')
def logout(request:Request,db:Session=Depends(session)):
    a=get_account(request,db);a.is_logged_in=False;commit(db);return {'data':{'loggedOut':True}}
@router.get('/account')
def account(request:Request,db:Session=Depends(session)):
    return {'data':account_data(get_account(request,db))}
@router.get('/transaction-statuses')
def transaction_statuses(db:Session=Depends(session)):
    return {'data':[{'code':s.code,'title':s.title} for s in db.query(TransactionStatus).order_by(TransactionStatus.sort_order)]}
@router.get('/item-statuses')
def item_statuses(request:Request,db:Session=Depends(session)):
    get_account(request,db)
    return {'data':[{'code':s.code,'title':s.title,'redemptionPercent':s.redemption_percent} for s in db.query(ItemStatus).order_by(ItemStatus.sort_order)]}

@router.get('/categories')
def list_categories(db:Session=Depends(session)):
    return {'data':[category_data(c) for c in db.query(Category).order_by(Category.name)]}
@router.get('/categories/{categoryId}')
def get_category(categoryId:str,db:Session=Depends(session)):
    return {'data':category_data(c) if (c:=db.get(Category,ident(categoryId))) else {}}
@router.post('/categories',status_code=201)
def create_category(data:dict,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'});body(data,('name','description'),('name',))
    name=string(data['name'],'name',100)
    if db.query(Category).filter_by(name=name).first():fail(409,'CATEGORY_ALREADY_EXISTS','Категория уже существует')
    if data.get('description') is not None and (not isinstance(data['description'],str) or len(data['description'])>500):fail(400,'VALIDATION_ERROR','Неверное описание','description')
    c=Category(name=name,description=data.get('description'));db.add(c);commit(db)
    return {'data':category_data(c)}
@router.patch('/categories/{categoryId}')
def update_category(categoryId:str,data:dict,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'});body(data,('name','description'))
    if not data:fail(400,'VALIDATION_ERROR','Пустое тело')
    c=db.get(Category,ident(categoryId))
    if not c:fail(404,'CATEGORY_NOT_FOUND','Категория отсутствует')
    if 'name' in data:
        name=string(data['name'],'name',100)
        if db.query(Category).filter(Category.name==name,Category.id!=c.id).first():fail(409,'CATEGORY_ALREADY_EXISTS','Название занято')
        c.name=name
    if 'description' in data:
        if data['description'] is not None and (not isinstance(data['description'],str) or len(data['description'])>500):fail(400,'VALIDATION_ERROR','Некорректное описание')
        c.description=data['description']
    commit(db);return {'data':category_data(c)}
@router.delete('/categories/{categoryId}')
def delete_category(categoryId:str,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'});c=db.get(Category,ident(categoryId))
    if not c:fail(404,'CATEGORY_NOT_FOUND','Категория отсутствует')
    if db.query(PledgeItem).filter_by(category_id=c.id).first():fail(409,'CATEGORY_HAS_PLEDGE_ITEMS','Категория содержит предметы залога')
    db.delete(c);commit(db);return {'data':{'deleted':True}}

@router.get('/pledge-items')
def list_pledges(categoryId:str|None=None,db:Session=Depends(session)):
    q=db.query(PledgeItem)
    if categoryId:q=q.filter_by(category_id=ident(categoryId,'categoryId'))
    return {'data':[pledge_data(p,db) for p in q.order_by(PledgeItem.name)]}
@router.get('/pledge-items/{pledgeItemId}')
def get_pledge(pledgeItemId:str,db:Session=Depends(session)):
    p=db.get(PledgeItem,ident(pledgeItemId));return {'data':pledge_data(p,db) if p else {}}

def pledge_fields(data,db,required=False):
    allowed=('categoryId','name','description','estimatedPrice','weightGrams','isAccepted')
    body(data,allowed,('categoryId','name','estimatedPrice','weightGrams') if required else ())
    res={}
    if 'categoryId' in data:
        v=ident(data['categoryId'],'categoryId')
        if not db.get(Category,v):fail(404,'CATEGORY_NOT_FOUND','Категория не найдена')
        res['category_id']=v
    if 'name' in data:res['name']=string(data['name'],'name',200)
    if 'description' in data:
        if data['description'] is not None and (not isinstance(data['description'],str) or len(data['description'])>1000):fail(400,'VALIDATION_ERROR','Описание некорректно')
        res['description']=data['description']
    if 'estimatedPrice' in data:res['estimated_price']=money(data['estimatedPrice'],'estimatedPrice')
    if 'weightGrams' in data:
        v=data['weightGrams']
        if type(v)!=int or v<1:fail(400,'VALIDATION_ERROR','Вес должен быть положительным целым','weightGrams')
        res['weight_grams']=v
    if 'isAccepted' in data:
        if not isinstance(data['isAccepted'],bool):fail(400,'VALIDATION_ERROR','Ожидается boolean','isAccepted')
        res['is_accepted']=data['isAccepted']
    return res
@router.post('/pledge-items',status_code=201)
def create_pledge(data:dict,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'});p=PledgeItem(**pledge_fields(data,db,True));db.add(p);commit(db);return {'data':pledge_data(p,db)}
@router.patch('/pledge-items/{pledgeItemId}')
def update_pledge(pledgeItemId:str,data:dict,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'});p=db.get(PledgeItem,ident(pledgeItemId))
    if not p:fail(404,'PLEDGE_ITEM_NOT_FOUND','Предмет не найден')
    changes=pledge_fields(data,db)
    if not changes:fail(400,'VALIDATION_ERROR','Пустое тело')
    for key,val in changes.items():setattr(p,key,val)
    commit(db);return {'data':pledge_data(p,db)}
@router.delete('/pledge-items/{pledgeItemId}')
def delete_pledge(pledgeItemId:str,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'});p=db.get(PledgeItem,ident(pledgeItemId))
    if not p:fail(404,'PLEDGE_ITEM_NOT_FOUND','Предмет не найден')
    if db.query(TransactionItem).filter_by(pledge_item_id=p.id).first():fail(409,'PLEDGE_ITEM_IN_TRANSACTIONS','Предмет используется в транзакции')
    db.delete(p);commit(db);return {'data':{'deleted':True}}

@router.get('/transactions')
def list_transactions(request:Request,statusCode:str|None=None,db:Session=Depends(session)):
    a=get_account(request,db);q=db.query(Transaction)
    if a.role=='USER':q=q.filter_by(account_id=a.id)
    if statusCode:
        if not db.get(TransactionStatus,statusCode):fail(400,'VALIDATION_ERROR','Неизвестный статус','statusCode')
        q=q.filter_by(status_code=statusCode)
    return {'data':[transaction_data(t,db) for t in q.order_by(Transaction.created_at.desc())]}

def locate_transaction(transactionId,request,db,roles=None):
    a=get_account(request,db,roles);t=db.get(Transaction,ident(transactionId,'transactionId'))
    if not t or (a.role=='USER' and t.account_id!=a.id):fail(404,'TRANSACTION_NOT_FOUND','Транзакция отсутствует')
    return t
@router.get('/transactions/{transactionId}')
def get_transaction(transactionId:str,request:Request,db:Session=Depends(session)):
    a=get_account(request,db)
    t=db.get(Transaction,ident(transactionId,'transactionId'))
    if not t or (a.role=='USER' and t.account_id!=a.id):return {'data':{}}
    return {'data':transaction_data(t,db,True)}

def date_input(v,field):
    try:return date.fromisoformat(v) if isinstance(v,str) else (_ for _ in ()).throw(ValueError())
    except ValueError:fail(400,'VALIDATION_ERROR','Дата должна быть YYYY-MM-DD',field)

def add_item(db,t,data):
    body(data,('pledgeItemId','quantity','unitValue','statusCode'),('pledgeItemId','quantity'))
    p=db.get(PledgeItem,ident(data['pledgeItemId'],'pledgeItemId'))
    if not p:fail(404,'PLEDGE_ITEM_NOT_FOUND','Предмет не найден')
    if not p.is_accepted:fail(409,'PLEDGE_ITEM_NOT_ACCEPTED','Предмет не принимается')
    q=data['quantity']
    if type(q)!=int or not 1<=q<=1000:fail(400,'VALIDATION_ERROR','Количество от 1 до 1000','quantity')
    if db.query(TransactionItem).filter_by(transaction_id=t.id,pledge_item_id=p.id).first():fail(409,'TRANSACTION_ITEM_ALREADY_EXISTS','Позиция уже добавлена')
    status=data.get('statusCode','APPRAISAL')
    if not db.get(ItemStatus,status):fail(400,'VALIDATION_ERROR','Неизвестный статус','statusCode')
    item=TransactionItem(transaction_id=t.id,pledge_item_id=p.id,quantity=q,unit_value=money(data.get('unitValue',float(p.estimated_price)),'unitValue'),status_code=status)
    db.add(item);db.flush();return item

@router.post('/transactions',status_code=201)
def create_transaction(data:dict,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'OPERATOR','ADMIN'})
    body(data,('accountId','returnDate','loanRatioPercent','dailyRatePercent','comment','items'),('accountId','returnDate','loanRatioPercent','dailyRatePercent'))
    a=db.get(Account,ident(data['accountId'],'accountId'))
    if not a or a.role!='USER':fail(404,'ACCOUNT_NOT_FOUND','Пользователь не найден')
    issued=date.today();ret=date_input(data['returnDate'],'returnDate')
    if ret<=issued:fail(400,'VALIDATION_ERROR','Дата возврата должна быть позднее текущей','returnDate')
    ratio=data['loanRatioPercent']
    if type(ratio)!=int or not 1<=ratio<=100:fail(400,'VALIDATION_ERROR','Доля займа от 1 до 100','loanRatioPercent')
    rate=money(data['dailyRatePercent'],'dailyRatePercent',Decimal('0'),Decimal('10'))
    note=data.get('comment')
    if note is not None and (not isinstance(note,str) or len(note)>500):fail(400,'VALIDATION_ERROR','Комментарий неверный')
    items=data.get('items',[])
    if not isinstance(items,list):fail(400,'VALIDATION_ERROR','items должен быть массивом','items')
    t=Transaction(account_id=a.id,status_code='NEW',issue_date=issued,return_date=ret,loan_ratio_percent=ratio,daily_rate_percent=rate,comment=note)
    db.add(t);db.flush()
    for it in items:add_item(db,t,it)
    commit(db);return {'data':transaction_data(t,db,True)}

def patch_transaction(t,data,db):
    allowed=('returnDate','statusCode','comment','addItems','updateItems','removeItemIds')
    body(data,allowed)
    if not data:fail(400,'VALIDATION_ERROR','Пустое тело')
    if t.status_code in {'REDEEMED','SOLD','CANCELLED'}:fail(409,'TRANSACTION_CLOSED','Транзакция закрыта')
    if 'returnDate' in data:
        ret=date_input(data['returnDate'],'returnDate')
        if ret<=t.issue_date:fail(400,'VALIDATION_ERROR','Дата раньше даты выдачи')
        if ret>t.return_date and t.status_code in {'ACTIVE','OVERDUE'} and 'statusCode' not in data:
            t.status_code='EXTENDED'
        t.return_date=ret
    if 'comment' in data:
        if data['comment'] is not None and (not isinstance(data['comment'],str) or len(data['comment'])>500):fail(400,'VALIDATION_ERROR','Неверный комментарий')
        t.comment=data['comment']
    if 'removeItemIds' in data:
        if not isinstance(data['removeItemIds'],list):fail(400,'VALIDATION_ERROR','Неверный список')
        for itemid in data['removeItemIds']:
            it=db.get(TransactionItem,ident(itemid))
            if not it or it.transaction_id!=t.id:fail(404,'TRANSACTION_ITEM_NOT_FOUND','Позиция отсутствует')
            db.delete(it)
        db.flush()
    if 'updateItems' in data:
        if not isinstance(data['updateItems'],list):fail(400,'VALIDATION_ERROR','Неверный список')
        for change in data['updateItems']:
            body(change,('id','quantity','unitValue','statusCode'),('id',))
            it=db.get(TransactionItem,ident(change['id']))
            if not it or it.transaction_id!=t.id:fail(404,'TRANSACTION_ITEM_NOT_FOUND','Позиция отсутствует')
            if 'quantity' in change:
                if type(change['quantity'])!=int or not 1<=change['quantity']<=1000:fail(400,'VALIDATION_ERROR','Неверное количество')
                it.quantity=change['quantity']
            if 'unitValue' in change:it.unit_value=money(change['unitValue'],'unitValue')
            if 'statusCode' in change:
                if not db.get(ItemStatus,change['statusCode']):fail(400,'VALIDATION_ERROR','Неверный статус')
                it.status_code=change['statusCode']
    if 'addItems' in data:
        if not isinstance(data['addItems'],list):fail(400,'VALIDATION_ERROR','Неверный список')
        for item in data['addItems']:add_item(db,t,item)
    if 'statusCode' in data:
        status=data['statusCode']
        if not db.get(TransactionStatus,status):fail(400,'VALIDATION_ERROR','Неверный статус транзакции','statusCode')
        if status=='SOLD' and (t.status_code!='OVERDUE' or date.today()<t.return_date+timedelta(days=30)):
            fail(409,'SALE_NOT_ALLOWED','Реализация только просроченного имущества после 30 дней')
        t.status_code=status
        if status in ('SOLD','REDEEMED'):
            t.completed_at=datetime.now(timezone.utc)
            for it in db.query(TransactionItem).filter_by(transaction_id=t.id):
                if status=='REDEEMED':it.status_code='REDEEMED'
                elif it.status_code!='REDEEMED':it.status_code='SOLD'
    commit(db)
    return {'data':transaction_data(t,db,True)}
@router.patch('/transactions/{transactionId}')
def update_transaction(transactionId:str,data:dict,request:Request,db:Session=Depends(session)):
    t=locate_transaction(transactionId,request,db,{'OPERATOR','ADMIN'})
    return patch_transaction(t,data,db)
@router.patch('/users/{userId}/transactions/{transactionId}')
def update_user_transaction(userId:str,transactionId:str,data:dict,request:Request,db:Session=Depends(session)):
    t=locate_transaction(transactionId,request,db,{'OPERATOR','ADMIN'})
    if t.account_id!=ident(userId,'userId'):fail(404,'TRANSACTION_NOT_FOUND','Транзакция пользователя не найдена')
    body(data,('returnDate','comment'))
    return patch_transaction(t,data,db)

@router.get('/operators')
def list_operators(request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'})
    return {'data':[account_data(a,True) for a in db.query(Account).filter_by(role='OPERATOR')]}
@router.get('/operators/{operatorId}')
def get_operator(operatorId:str,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'});a=db.get(Account,ident(operatorId))
    if not a or a.role!='OPERATOR':return {'data':{}}
    return {'data':account_data(a,True)}
@router.post('/operators',status_code=201)
def create_operator(data:dict,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'});body(data,('email','password','fullName'),('email','password','fullName'))
    email=clean_email(data['email'])
    if db.query(Account).filter_by(email=email).first():fail(409,'EMAIL_ALREADY_EXISTS','Email существует')
    a=Account(email=email,full_name=string(data['fullName'],'fullName'),password_hash=hash_password(clean_password(data['password'])),role='OPERATOR',email_confirmed=True)
    db.add(a);commit(db);return {'data':account_data(a,True)}
@router.patch('/operators/{operatorId}')
def update_operator(operatorId:str,data:dict,request:Request,db:Session=Depends(session)):
    get_account(request,db,{'ADMIN'});body(data,('email','fullName','password','isBlocked'))
    if not data:fail(400,'VALIDATION_ERROR','Пустое тело')
    a=db.get(Account,ident(operatorId))
    if not a or a.role!='OPERATOR':fail(404,'OPERATOR_NOT_FOUND','Оператор не найден')
    if 'email' in data:
        new=clean_email(data['email'])
        if db.query(Account).filter(Account.email==new,Account.id!=a.id).first():fail(409,'EMAIL_ALREADY_EXISTS','Email уже занят')
        a.email=new
    if 'fullName' in data:a.full_name=string(data['fullName'],'fullName')
    if 'password' in data:a.password_hash=hash_password(clean_password(data['password']))
    if 'isBlocked' in data:
        if type(data['isBlocked'])!=bool:fail(400,'VALIDATION_ERROR','isBlocked должен быть boolean')
        a.is_blocked=data['isBlocked']
        if a.is_blocked:a.is_logged_in=False
    commit(db);return {'data':account_data(a,True)}
