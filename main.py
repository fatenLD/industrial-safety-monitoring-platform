from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn
import json


class SensorMeasure(BaseModel):
   name : str
   timestamp : str
   value: str 
   type: str
   serialnumber:str
  

class SensorData(BaseModel):
    name : str
    serialnumber :str
    connection : str

class body(BaseModel):
    name : str
    serialnumber :str
    connection : str

app = FastAPI()


def load_measure():
    with open("measure.json","r") as f:
        measure=json.load(f)
        return measure
    
def load_data():
    with open("data.json","r") as f:
        data=json.load(f)
        return data


def dump_measure(measures:list):
    with open("measure.json","w") as f:
        json.dump(measures, f)


def dump_data(data:list):
    with open("data.json","w") as f:
        json.dump(data, f)        
        
                        
@app.post("/sensorsmeasure/")
async def save_sensor_measure(measure:SensorMeasure):
    measures=load_measure()
    measures.append(vars(measure))
    dump_measure(measures)


@app.post("/sensorsdata/")
async def save_sensor_data(data:SensorData):
    dataa=load_data()
    dataa.append(vars(data))
    dump_data(dataa)    
    


@app.get("/sensormeasure/")
async def get_sensor_data():
    l=load_measure()
    return l


@app.get("/sensor/{serialnumber}/")
async def get_data(serialnumber):
    l=load_measure()
    nl=[]
    for measure in l :
        if measure.get("serialnumber")==serialnumber :
            nl.append(measure)
            
    return nl
   

@app.get("/sensorname/")
async def get_existingsensors():
    l=load_data()
    return l
    

@app.put("/sensorupdate/{serialnumber}")
async def update_data(serialnumber):
    data=load_data()
    
    for d in data:
        if d.get("serialnumber")==serialnumber:
            data.remove(d)
            n=body.name
            c=body.connection
            data.append({"name":n , "serialnumber":serialnumber , "connection":c})
    return data

            

  



if __name__ == "__main__":
    uvicorn.run("main:app", host="localhost", port=8000, reload=True)
