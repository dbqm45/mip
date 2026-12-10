from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"


class AccountChange(Base):
    __tablename__ = "account_changes"


class LoyaltyPoints(Base):
    __tablename__ = "loyalty_points"
