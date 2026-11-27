from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import logging

from cadastre_core.services.auth import authenticate
from cadastre_core.services.data import demo_parcels as load_parcels
from cadastre_core.services.copilot import CadastreCopilot

# Configure Logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="CadastreAI Enterprise API",
    description="Next-Gen API for CadastreAI",
    version="2.0.0"
)

# Allow CORS for Next.js Frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Models
class LoginRequest(BaseModel):
    username: str
    password: str

class ChatRequest(BaseModel):
    message: str
    context: str = ""

@app.get("/")
def read_root():
    return {"status": "CadastreAI API is running"}

@app.post("/api/auth/login")
def login(req: LoginRequest):
    user_data = authenticate(req.username, req.password)
    if user_data:
        return {"success": True, "username": user_data["username"], "role": user_data["role"], "token": "mock-jwt-token"}
    raise HTTPException(status_code=401, detail="Invalid credentials")

@app.get("/api/parcels")
def get_parcels():
    try:
        # Load parcels using the existing data service
        parcels_gdf = load_parcels()
        if parcels_gdf is not None:
            # Convert to GeoJSON format for the frontend map
            return {"type": "FeatureCollection", "features": parcels_gdf.__geo_interface__["features"]}
        return {"type": "FeatureCollection", "features": []}
    except Exception as e:
        logger.error(f"Error loading parcels: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to load parcels")

@app.post("/api/copilot/chat")
def copilot_chat(req: ChatRequest):
    try:
        # We need an API key; let's use the env var or the default one from the user
        import os
        api_key = os.environ.get("EXPLABS_API_KEY", "")
        
        # We mock a basic context for the copilot to function without the streamlit session
        mock_ctx = {
            "user_name": "API User",
            "active_project": "API Project",
            "active_survey_area": "System Wide",
            "total_parcels": 0,
            "total_structures": 0,
            "active_disputes": 0,
            "queue_size": 0,
            "crs": "EPSG:4326"
        }
        
        response_text = CadastreCopilot.generate_response(
            api_key=api_key,
            query=req.message,
            context=mock_ctx,
            routing_preference="deep_reasoning"
        )
        return {"response": response_text}
    except Exception as e:
        logger.error(f"Copilot error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
