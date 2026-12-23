"""Start one service: python -m shop web|payments|stock|cardnet"""

import os
import sys

import uvicorn

PORTS = {"web": 8000, "payments": 8001, "stock": 8002, "cardnet": 8003}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in PORTS:
        sys.exit(f"usage: python -m shop {'|'.join(PORTS)}")
    name = sys.argv[1]
    uvicorn.run(f"shop.{name}:app", host=os.environ.get("HOST", "127.0.0.1"), port=PORTS[name],
                log_level="warning", access_log=False)
