from fastapi import FastAPI

app = FastAPI()

@app.get("/")
def home():
    return {"message": "MWI Intelligence Agent is running"}