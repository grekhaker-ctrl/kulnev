"""
Модели базы данных SQLAlchemy.
"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text, Index
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy import create_engine

Base = declarative_base()


class Industry(Base):
    """Отрасли"""
    __tablename__ = "industries"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(100), unique=True, nullable=False)
    
    organizations = relationship("Organization", back_populates="industry")


class Organization(Base):
    """Организации"""
    __tablename__ = "organizations"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(500), nullable=False)
    type = Column(String(50))  # commercial, government, municipal
    city = Column(String(100))
    region = Column(String(100))
    website = Column(String(500))
    email = Column(String(255))
    phone = Column(String(50))
    industry_id = Column(Integer, ForeignKey("industries.id"), nullable=True)
    source_url = Column(String(1000))
    
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    status = Column(String(30), default="not_contacted")
    # not_contacted, first_sent, followup_7_sent, followup_30_sent
    # Отображаемые названия: Не отправлено, Первое отправлено, Follow-up 7 дней, Follow-up 30 дней
    
    do_not_contact = Column(Boolean, default=False)
    unsubscribed_at = Column(DateTime, nullable=True)
    unsubscribe_token = Column(String(64), unique=True, nullable=True)
    
    # Трекинг ответов
    has_reply    = Column(Boolean, default=False)   # компания ответила на письмо
    replied_at   = Column(DateTime, nullable=True)  # когда ответили
    reply_note   = Column(Text, nullable=True)      # краткое примечание к ответу

    # Для будущей лидогенерации
    lead_status = Column(String(50), nullable=True)
    # potential, in_progress, closed, rejected

    industry = relationship("Industry", back_populates="organizations")
    emails = relationship("EmailLog", back_populates="organization")
    proposals = relationship("Proposal", back_populates="organization")
    
    __table_args__ = (
        Index("idx_email", "email", unique=True),
        Index("idx_city", "city"),
        Index("idx_region", "region"),
        Index("idx_status", "status"),
        Index("idx_do_not_contact", "do_not_contact"),
    )


class EmailTemplate(Base):
    """Шаблоны писем"""
    __tablename__ = "email_templates"
    
    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True, nullable=False)
    # initial, followup_7, followup_30
    subject = Column(String(200), nullable=False)
    body_html = Column(Text, nullable=False)


class EmailLog(Base):
    """Логи отправки писем"""
    __tablename__ = "email_log"

    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    send_type = Column(String(30), nullable=False)
    # initial, followup_7, followup_30, manual, kp
    sent_at = Column(DateTime, default=datetime.utcnow)
    result = Column(String(20))  # success, failed
    error_message = Column(Text, nullable=True)

    organization = relationship("Organization", back_populates="emails")

    __table_args__ = (
        Index("idx_sent_at", "sent_at"),
        Index("idx_org_send_type", "organization_id", "send_type"),
    )


class Proposal(Base):
    """Коммерческие предложения"""
    __tablename__ = "proposals"

    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False)
    html_content = Column(Text, nullable=False)
    status = Column(String(20), default="draft")  # draft, sent
    created_at = Column(DateTime, default=datetime.utcnow)
    sent_at = Column(DateTime, nullable=True)

    organization = relationship("Organization", back_populates="proposals")

    __table_args__ = (
        Index("idx_proposal_org", "organization_id"),
        Index("idx_proposal_status", "status"),
    )
