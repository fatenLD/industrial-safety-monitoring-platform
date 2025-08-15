from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn
import json


class SensorData(BaseModel):
   name : str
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


@app.get("/sensor/{serienumber}/")
async def get_data(serienumber):
    l=load()
    nl=[]
    for dict in l :
        if dict.get("serienumber")==serienumber :
            nl.append(dict)
            
    return nl
   



@app.get("/sensorname/")
async def get_existingsensors():
    existing=[]
    l=load()
    
    for item in l :
        if item.get("name") not in existing and item.get("serienumber") not in existing :
            existing.append({item.get("name"),item.get("serienumber")})
    return existing




@app.put("/sensors/")
async def update_item(measure:SensorData):
    return measure


if __name__ == "__main__":
    uvicorn.run("main:app", host="localhost", port=8000, reload=True)
