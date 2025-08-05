from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn
import json


class SensorData(BaseModel):
   timestamp : str
   value: str 
   type: str
   serienumber:str


app = FastAPI()



def load():
    with open("data.json","r") as f:
        dataa=json.load(f)
        return dataa

def dump(dataa:list):
    with open("data.json","w") as f:
        json.dump(dataa, f)
        
                        




@app.post("/sensors/")
async def save_sensor_measure(measure:SensorData):
    data=load()
    data.append(vars(measure))
    dump(data)
    


@app.get("/sensors/")
async def get_sensor_data():
    l=load()
    return l


@app.put("/sensors/")
async def update_item(measure:SensorData):
    return measure


if __name__ == "__main__":
    uvicorn.run("main:app", host="localhost", port=8000, reload=True)
