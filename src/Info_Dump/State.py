

from pathlib import Path
import numpy as np
import json
import atmospherics

class AircraftState:
    def __init__(self): #This is wehre I'll store values that change while sim is running like- spped,altitude,etc so basically all that changes from UI of wind tunnel and doesnt come from .json
        self.model_type: str = "aircraft"    # "aircraft" or "wing", from the JSON "type" key
        self.aircraft_name: str | None = None
        self.airspeed: float | None = None      # In Kts By User Will Convert To m/s For Su2
        self.aoa: float | None = None           # degrees
        self.sideslip: float | None = None      # degrees
        self.altitude: float | None = None      # m
        self.max_airspeed: float | None = None    # In Knots
        self.max_altitude: float | None = None    # In Meters
        
        self.temperature_mode: str = "static"        # "dynamic" = layer table, "static" = one fixed temperature
        self.temperature: float | None = None   # K, filled by update_atmosphere
        self.static_temperature: float | None = None  # K, only used when temperature_mode is "static" this is the default
        self.pressure: float | None = None      # Pa, filled by weather module
        self.speed_of_sound: float | None = None      # m/s, filled by atmospherics
        self.mach_no: float | None = None        # calculated from airspeed and speed_of_sound
        self.gravity: float | None = None             # m/s^2, filled by atmospherics
        self.solver_mode: str | None = None   # "EULER" or "RANS"
        self.turb_model: str | None = None    # "SA" or "SST", only used for RANS
        self.iterations: int | None = None
        self.visual_mode: str = "surface"      # "surface" or "volume", which SU2 output file to show
        self.mesh_path: Path | None = None
        self.keep_bg_normal = True

        # AeroMind
        self.ai_provider: str = "Gemini"
        self.api_key: str = ""
        self.load_env_file()


    def update_atmosphere(self):
        # Sends the user's altitude + temperature offset to the C++ model
        # and stores what comes back.
        if self.altitude is None:
            raise ValueError("altitude has not been set")

        if self.max_altitude is not None and self.altitude > self.max_altitude:
            raise ValueError(f"altitude {self.altitude} m is above this aircraft's limit ({self.max_altitude} m)")

        if self.temperature_mode == "static":
            if self.static_temperature is None:
                raise ValueError("static_temperature has not been set")
            chosen_temperature = self.static_temperature
        
        elif self.temperature_mode == "dynamic":
            chosen_temperature = None        # None tells the C++ to use the layer table
        else:
            raise ValueError(f"temperature_mode must be 'dynamic' or 'static', got '{self.temperature_mode}'")

        atm = atmospherics.atmosphere(self.altitude, chosen_temperature)

        
        self.temperature = atm.temperature
        self.pressure = atm.pressure
        self.speed_of_sound = atm.speed_of_sound
        self.gravity = atm.gravity
        if self.airspeed is not None:
            self.mach_no = (self.airspeed * 1852 / 3600) / atm.speed_of_sound
        
    def set_airspeed(self, kts):
        # Called when the user sets or changes airspeed (knots).
        
        if self.max_airspeed is not None and kts > self.max_airspeed:
            raise ValueError(f"airspeed {kts} kts is above this aircraft's limit ({self.max_airspeed} kts)")
        
        self.airspeed = kts
        self.update_atmosphere()


     #FILL FROM JSON FILE
    def load_json(self, location):
        with open(location, "r") as f:
            aircraft_preset = json.load(f)

        # "type" is read first because the required keys depend on it
        if "type" not in aircraft_preset:
            raise ValueError("Missing required value in JSON: 'type' (must be 'aircraft' or 'wing')")
        model_type = aircraft_preset["type"]
        if model_type not in ("aircraft", "wing"):
            raise ValueError(f"'type' must be 'aircraft' or 'wing', got '{model_type}'")

        # Required values
        Required_Values = [
            "aircraft_name",
            "max_airspeed",
            "max_altitude",
            "wing_area",
            "wingspan",
            "nose_to_tail_axis",   # for a wing: the chordwise axis ("nose" = leading edge)
            "towards_nose",        # for a wing: which end of that axis the leading edge is on
            "height_axis",
            "towards_up",
        ]
        if model_type == "aircraft":
            Required_Values.append("length")   # a bare wing has no fuselage length

        missing = [key for key in Required_Values if key not in aircraft_preset]
        if missing:
            raise ValueError(f"Missing required values in JSON: {missing}")

        # Plane
        self.model_type = model_type
        self.aircraft_name = aircraft_preset["aircraft_name"]

        # Structural data
        self.max_airspeed = aircraft_preset["max_airspeed"]  # In knots
        self.max_altitude = aircraft_preset["max_altitude"]  # In meters

        self.length = aircraft_preset.get("length")          # None for wings
        self.wingspan = aircraft_preset["wingspan"]
        self.wing_area = aircraft_preset["wing_area"]        # m^2, becomes REF_AREA in the cfg

        # Manual axis mapping, required, no auto-detect
        self.nose_to_tail_axis = aircraft_preset["nose_to_tail_axis"]
        self.towards_nose = aircraft_preset["towards_nose"]

        self.height_axis = aircraft_preset["height_axis"]
        self.towards_up = aircraft_preset["towards_up"]



   # Writing To ENV

    def load_env_file(self):
        env_path = Path(".env")
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                if "=" in line and not line.startswith("#"):
                    key, value = line.split("=", 1)
                    key, value = key.strip(), value.strip()
                    if key == "AI_PROVIDER" and value:
                        self.ai_provider = value
                    elif key == "API_KEY" and value:
                        self.api_key = value

    def save_env_file(self):
        env_path = Path(".env")
        env_data = {}
        if env_path.exists():
            for line in env_path.read_text().splitlines():
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    env_data[k.strip()] = v.strip()
            
            env_data["AI_PROVIDER"] = self.ai_provider
            env_data["API_KEY"] = self.api_key
            
            # Write back to .env
            lines = [f"{k}={v}" for k, v in env_data.items()]
            env_path.write_text("\n".join(lines) + "\n")
        
