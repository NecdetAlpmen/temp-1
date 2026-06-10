"""Entry point for the FreshMart grocery order voice agent."""

import os

import uvicorn

from grocery_agent.agent import app

if __name__ == "__main__":
    uvicorn.run(
        app.fastapi_app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", 8000)),
    )
