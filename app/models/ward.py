from sqlalchemy import Column, String, Float, Integer
from app.database import Base
 
 
class Ward(Base):
    __tablename__ = "wards"
 
    ward_id = Column(String(15), primary_key=True)
    name = Column(String(100), nullable=False)        # e.g. "Karol Bagh Ward 7B"
    city = Column(String(100), nullable=False, default="Delhi")
 
    # Bounding box — used to filter nodes and complaints by ward
    lat_min = Column(Float, nullable=False)
    lat_max = Column(Float, nullable=False)
    lng_min = Column(Float, nullable=False)
    lng_max = Column(Float, nullable=False)
 
    # Center point — used for map fly-to
    center_lat = Column(Float, nullable=False)
    center_lng = Column(Float, nullable=False)
 
    # Demographics — used by Grief Score and Equity Map
    population = Column(Integer, nullable=True)
    income_level = Column(String(10), nullable=True)  # "low" | "medium" | "high"
 
    # Trust Score (cached here, recalculated weekly)
    trust_score = Column(Float, default=50.0)
 
    def __repr__(self):
        return f"<Ward {self.ward_id} | {self.name}>"