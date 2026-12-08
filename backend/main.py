from fastapi import FastAPI

app = FastAPI(
    title="Sales AI Agent",
    description="AI Lead Generation & Qualification System",
    version="1.0.0"
)

@app.get("/")
def home():
    return {"message": "Sales AI Agent API is running"}
