from fastapi import FastAPI

app = FastAPI(
    title="Tomato Live API",
    description="Real-time food delivery dispatch and tracking backend",
    version="1.0.0",
)


@app.get("/")
def root():
    return {
        "message": "Welcome to Tomato Live API",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}