from fastapi import FastAPI

# Create the FastAPI application
app = FastAPI(
    title="Multimedia AI Vision Assistant Backend",
    version="1.0.0"
)


# Define our first endpoint
@app.get("/api/v1/health")
def health_check():
    return {
        "status": "ok",
        "service": "Multimedia AI Vision Assistant Backend"
    }