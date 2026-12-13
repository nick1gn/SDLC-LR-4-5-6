"""Idempotent demo data seeding. Passwords below are TEST ONLY."""
from db import init_db,SessionLocal,Account,Category,PledgeItem,Transaction,TransactionItem
from security import hash_password
from datetime import date
from decimal import Decimal
from sqlalchemy import select

def seed():
    init_db()
    with SessionLocal() as db:
        users=[('44444444-4444-4444-8444-444444444401','admin@pawn.example','Admin12345!','Лебедева Анна Сергеевна','ADMIN'),('44444444-4444-4444-8444-444444444402','operator@pawn.example','Oper12345!','Захаров Дмитрий Игоревич','OPERATOR'),('44444444-4444-4444-8444-444444444403','ivanov@pawn.example','User12345!','Иванов Иван Иванович','USER')]
        for uid,email,password,name,role in users:
            if not db.get(Account,uid):db.add(Account(id=uid,email=email,password_hash=hash_password(password),full_name=name,role=role,email_confirmed=True,is_logged_in=False))
        cats=[('11111111-1111-4111-8111-111111111101','Ювелирные изделия','Изделия из золота и серебра'),('11111111-1111-4111-8111-111111111102','Электроника','Смартфоны и ноутбуки')]
        for uid,name,desc in cats:
            if not db.get(Category,uid):db.add(Category(id=uid,name=name,description=desc))
        db.flush()
        goods=[('22222222-2222-4222-8222-222222222201',cats[0][0],'Кольцо золотое, проба 585',800,3),('22222222-2222-4222-8222-222222222202',cats[0][0],'Цепочка золотая',2100,12),('22222222-2222-4222-8222-222222222203',cats[1][0],'Смартфон среднего класса',450,180)]
        for uid,cat,name,price,weight in goods:
            if not db.get(PledgeItem,uid):db.add(PledgeItem(id=uid,category_id=cat,name=name,estimated_price=price,weight_grams=weight,is_accepted=True))
        db.commit()
if __name__=='__main__':seed();print('Demo data created')
