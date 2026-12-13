"""SQLAlchemy data model matching laboratory work 2 ('Ломбард')."""
import os
import uuid
from datetime import datetime, timezone
from sqlalchemy import (create_engine, Column, String, Integer, DateTime, Date, Boolean,
                        Numeric, Uuid, ForeignKey, CheckConstraint, UniqueConstraint, SmallInteger, Text)
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./pawn_local.db')
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {})
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
Base = declarative_base()
def uid(): return str(uuid.uuid4())
def now(): return datetime.now(timezone.utc)

class TransactionStatus(Base):
    __tablename__='transaction_statuses'
    code=Column(String(32), primary_key=True); title=Column(String(100),nullable=False,unique=True); sort_order=Column(SmallInteger,nullable=False,unique=True)
class ItemStatus(Base):
    __tablename__='item_statuses'
    code=Column(String(32), primary_key=True); title=Column(String(100),nullable=False,unique=True); redemption_percent=Column(SmallInteger, nullable=False); sort_order=Column(SmallInteger,nullable=False,unique=True)
    __table_args__=(CheckConstraint('redemption_percent between 0 and 100'),)
class Category(Base):
    __tablename__='categories'
    id=Column(Uuid(as_uuid=False),primary_key=True,default=uid); name=Column(String(100),nullable=False,unique=True);description=Column(String(500));created_at=Column(DateTime(timezone=True),nullable=False,default=now);updated_at=Column(DateTime(timezone=True),nullable=False,default=now,onupdate=now)
class Account(Base):
    __tablename__='accounts'
    id=Column(Uuid(as_uuid=False),primary_key=True,default=uid);email=Column(String(320),nullable=False,unique=True);password_hash=Column(Text,nullable=False);full_name=Column(String(200),nullable=False);role=Column(String(16),nullable=False);email_confirmed=Column(Boolean,nullable=False,default=False);is_logged_in=Column(Boolean,nullable=False,default=False);is_blocked=Column(Boolean,nullable=False,default=False);created_at=Column(DateTime(timezone=True),nullable=False,default=now);updated_at=Column(DateTime(timezone=True),nullable=False,default=now,onupdate=now)
    __table_args__=(CheckConstraint("role IN ('USER','OPERATOR','ADMIN')"),)
class PledgeItem(Base):
    __tablename__='pledge_items'
    id=Column(Uuid(as_uuid=False),primary_key=True,default=uid);category_id=Column(Uuid(as_uuid=False),ForeignKey('categories.id',ondelete='RESTRICT'),nullable=False);name=Column(String(200),nullable=False);description=Column(String(1000));estimated_price=Column(Numeric(10,2),nullable=False);weight_grams=Column(Integer,nullable=False);is_accepted=Column(Boolean,nullable=False,default=True);created_at=Column(DateTime(timezone=True),nullable=False,default=now);updated_at=Column(DateTime(timezone=True),nullable=False,default=now,onupdate=now)
    __table_args__=(CheckConstraint('estimated_price > 0'),CheckConstraint('weight_grams > 0'))
class Transaction(Base):
    __tablename__='transactions'
    id=Column(Uuid(as_uuid=False),primary_key=True,default=uid);account_id=Column(Uuid(as_uuid=False),ForeignKey('accounts.id',ondelete='RESTRICT'),nullable=False);status_code=Column(String(32),ForeignKey('transaction_statuses.code'),nullable=False,default='NEW');issue_date=Column(Date,nullable=False);return_date=Column(Date,nullable=False);loan_ratio_percent=Column(SmallInteger,nullable=False);daily_rate_percent=Column(Numeric(5,2),nullable=False);comment=Column(String(500));completed_at=Column(DateTime(timezone=True));created_at=Column(DateTime(timezone=True),nullable=False,default=now);updated_at=Column(DateTime(timezone=True),nullable=False,default=now,onupdate=now)
    __table_args__=(CheckConstraint('return_date > issue_date'),CheckConstraint('loan_ratio_percent between 1 and 100'),CheckConstraint('daily_rate_percent between 0 and 10'))
class TransactionItem(Base):
    __tablename__='transaction_items'
    id=Column(Uuid(as_uuid=False),primary_key=True,default=uid);transaction_id=Column(Uuid(as_uuid=False),ForeignKey('transactions.id',ondelete='CASCADE'),nullable=False);pledge_item_id=Column(Uuid(as_uuid=False),ForeignKey('pledge_items.id',ondelete='RESTRICT'),nullable=False);quantity=Column(Integer,nullable=False);unit_value=Column(Numeric(10,2),nullable=False);status_code=Column(String(32),ForeignKey('item_statuses.code'),nullable=False,default='APPRAISAL');created_at=Column(DateTime(timezone=True),nullable=False,default=now);updated_at=Column(DateTime(timezone=True),nullable=False,default=now,onupdate=now)
    __table_args__=(UniqueConstraint('transaction_id','pledge_item_id',name='uq_transaction_pledge'),CheckConstraint('quantity between 1 and 1000'),CheckConstraint('unit_value > 0'))

STATUS_TRANSACTIONS=[('NEW','Новая'),('ACTIVE','Действует'),('EXTENDED','Продлена'),('OVERDUE','Просрочена'),('REDEEMED','Выкуплена'),('SOLD','Реализована'),('CANCELLED','Отменена')]
STATUS_ITEMS=[('APPRAISAL','На оценке',0),('APPRAISED','Оценена',0),('STORED','На хранении',0),('REDEEMED','Выкуплена',100),('SOLD','Реализована',0)]
def init_db():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if not db.query(TransactionStatus).first():
            db.add_all([TransactionStatus(code=c,title=t,sort_order=i) for i,(c,t) in enumerate(STATUS_TRANSACTIONS,1)])
        if not db.query(ItemStatus).first():
            db.add_all([ItemStatus(code=c,title=t,redemption_percent=p,sort_order=i) for i,(c,t,p) in enumerate(STATUS_ITEMS,1)])
        db.commit()
