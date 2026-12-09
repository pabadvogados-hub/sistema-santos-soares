"""Tabelas do modulo Tributario. Usam o mesmo Base do app: o init_db() as cria no startup.

trib_consultas  um registro por Raio-X (tipo='raiox') ou coleta de cliente (tipo='cliente')
trib_cache      resposta paga guardada por CNPJ+fonte; vale 24h (nao cobra de novo)
trib_gastos     cada consulta paga (fonte, CNPJ, valor, data): base do teto mensal
"""
from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..database import Base


class TribConsulta(Base):
    __tablename__ = 'trib_consultas'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tipo: Mapped[str] = mapped_column(String(20), index=True)          # raiox | cliente
    cnpj: Mapped[str] = mapped_column(String(14), index=True)
    status: Mapped[str] = mapped_column(String(20), default='rodando')  # rodando | pronto | erro
    usuario_email: Mapped[str] = mapped_column(String(200), default='')
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    razao_social: Mapped[str] = mapped_column(String(300), default='')
    total_divida: Mapped[float] = mapped_column(Float, default=0.0)
    veredito: Mapped[str] = mapped_column(String(30), default='')
    resultado: Mapped[str] = mapped_column(Text, default='{}')          # JSON
    erro: Mapped[str] = mapped_column(String(300), default='')


class TribCache(Base):
    __tablename__ = 'trib_cache'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cnpj: Mapped[str] = mapped_column(String(14), index=True)
    fonte: Mapped[str] = mapped_column(String(40))
    obtido_em: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    payload: Mapped[str] = mapped_column(Text, default='{}')            # JSON da resposta


class TribGasto(Base):
    __tablename__ = 'trib_gastos'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fonte: Mapped[str] = mapped_column(String(40))
    cnpj: Mapped[str] = mapped_column(String(14), index=True)
    valor: Mapped[float] = mapped_column(Float, default=0.0)
    data: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
