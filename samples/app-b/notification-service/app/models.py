from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class NotificationTemplate(Base):
    __tablename__ = "notification_templates"
