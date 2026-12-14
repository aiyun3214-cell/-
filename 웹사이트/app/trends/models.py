"""트렌드 영상 테이블. 기존 테이블(models.py)은 건드리지 않고 같은 Base에 새로 등록한다."""
from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String, Text, UniqueConstraint

from ..db import Base


class TrendVideo(Base):
    __tablename__ = "trend_videos"
    id = Column(Integer, primary_key=True, autoincrement=True)
    url = Column(String(500), nullable=False)             # 사용자가 준 주소(정리된 https)
    platform = Column(String(12), nullable=False)         # youtube / tiktok / instagram
    kind = Column(String(10), nullable=False)             # shorts / video / reel / post
    video_id = Column(String(60), nullable=False)
    title = Column(String(200))                           # 원본 제목(정리·길이 제한)
    thumbnail_url = Column(String(500))                   # 주소만 저장. 이미지 파일은 복사하지 않음
    meta_source = Column(String(10), nullable=False, default="oembed")  # oembed / og / manual
    field = Column(String(20))                            # 패션 / 여행 / 챌린지 / 음식 / 밈 ...
    rank = Column(Integer)
    embed_url = Column(String(500))
    embeddable = Column(Integer, nullable=False, default=1)  # 0이면 모달에서 원본 링크만 보여 줌
    analysis_json = Column(Text)
    analysis_model = Column(String(60))
    analysis_at = Column(DateTime)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    fetched_at = Column(DateTime)                         # 썸네일 주소는 만료될 수 있어 수집 시각을 둔다
    __table_args__ = (UniqueConstraint("platform", "video_id", name="uq_trend_platform_video"),)
