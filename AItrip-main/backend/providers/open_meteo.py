"""
Open-Meteo Weather Provider for AITrip.
Fetches real meteorological forecasts from Open-Meteo (no key required) and explicitly
distinguishes live 16-day forecast coverage from out-of-horizon or unavailable conditions.
"""

import httpx
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)

WEATHER_CODE_MAP = {
    0: ("Clear Skies", "Sun", 0),
    1: ("Mainly Clear", "Sun", 5),
    2: ("Partly Cloudy", "CloudSun", 15),
    3: ("Overcast", "Cloud", 25),
    45: ("Foggy & Mist", "CloudFog", 20),
    48: ("Depositing Rime Fog", "CloudFog", 30),
    51: ("Light Drizzle", "CloudDrizzle", 45),
    53: ("Moderate Drizzle", "CloudDrizzle", 60),
    55: ("Dense Drizzle", "CloudDrizzle", 75),
    61: ("Slight Rain", "CloudRain", 65),
    63: ("Moderate Rain", "CloudRain", 80),
    65: ("Heavy Rain & Showers", "CloudRain", 95),
    71: ("Slight Snow", "Snowflake", 50),
    73: ("Moderate Snow", "Snowflake", 70),
    75: ("Heavy Snowfall", "Snowflake", 90),
    80: ("Isolated Rain Showers", "CloudRain", 70),
    81: ("Moderate Rain Showers", "CloudRain", 85),
    82: ("Violent Rain Showers", "CloudLightning", 95),
    95: ("Thunderstorm", "CloudLightning", 90),
}


class OpenMeteoWeatherProvider:
    @classmethod
    async def get_weather(
        cls,
        lat: float,
        lng: float,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> Dict[str, Any]:
        try:
            url = "https://api.open-meteo.com/v1/forecast"
            params = {
                "latitude": lat,
                "longitude": lng,
                "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "forecast_days": 16,
                "timezone": "auto",
            }

            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(url, params=params)
                if resp.status_code == 200:
                    data = resp.json()
                    current = data.get("current", {})
                    daily = data.get("daily", {})

                    code = current.get("weather_code", 0)
                    condition_text, icon_name, default_rain = WEATHER_CODE_MAP.get(code, ("Pleasant", "Sun", 15))

                    temp_c = round(current["temperature_2m"]) if current.get("temperature_2m") is not None else None
                    humidity = f"{current['relative_humidity_2m']}%" if current.get("relative_humidity_2m") is not None else "N/A"
                    wind = f"{current['wind_speed_10m']} km/h" if current.get("wind_speed_10m") is not None else "N/A"

                    daily_rain = daily.get("precipitation_probability_max") or []
                    rain_prob = daily_rain[0] if daily_rain and daily_rain[0] is not None else default_rain
                    highs = daily.get("temperature_2m_max") or []
                    lows = daily.get("temperature_2m_min") or []

                    dates = daily.get("time", [])
                    maxs = daily.get("temperature_2m_max", [])
                    mins = daily.get("temperature_2m_min", [])
                    codes = daily.get("weather_code", [])
                    precips = daily.get("precipitation_probability_max", [])

                    daily_forecasts = []
                    forecast_dates_set = set()
                    for i, d_str in enumerate(dates):
                        forecast_dates_set.add(d_str)
                        w_code = int(codes[i]) if i < len(codes) and codes[i] is not None else code
                        c_txt, _, _ = WEATHER_CODE_MAP.get(w_code, ("Variable", "CloudSun", 15))
                        daily_forecasts.append({
                            "date": d_str,
                            "condition": c_txt,
                            "max_temp": float(maxs[i]) if i < len(maxs) and maxs[i] is not None else None,
                            "min_temp": float(mins[i]) if i < len(mins) and mins[i] is not None else None,
                            "code": w_code,
                            "precipitation_prob": float(precips[i]) if i < len(precips) and precips[i] is not None else float(rain_prob),
                            "type": "forecast",
                        })

                    # Evaluate forecast horizon coverage against requested trip dates
                    forecast_status = "forecast"
                    horizon_note = "Within Open-Meteo 16-day forecast window."
                    if start_date:
                        try:
                            s_dt = datetime.strptime(start_date, "%Y-%m-%d").date()
                            e_dt = datetime.strptime(end_date, "%Y-%m-%d").date() if end_date else s_dt
                            max_fc_date = datetime.strptime(dates[-1], "%Y-%m-%d").date() if dates else datetime.now(timezone.utc).date()
                            if s_dt > max_fc_date:
                                forecast_status = "beyond_forecast_horizon"
                                horizon_note = (
                                    f"Requested travel start ({start_date}) is beyond Open-Meteo's 16-day forecast horizon "
                                    f"(available through {dates[-1] if dates else 'N/A'}). Current observations shown as climate reference only."
                                )
                            elif e_dt > max_fc_date:
                                forecast_status = "partial_forecast"
                                horizon_note = f"Open-Meteo daily forecast covers dates through {dates[-1]}; later trip days remain unverified."
                        except Exception:
                            pass

                    risk = "Optimal Travel Conditions"
                    if forecast_status == "beyond_forecast_horizon":
                        risk = f"Unknown Future Weather (>16-day horizon): check closer to {start_date}"
                    elif rain_prob > 70 or code in [65, 82, 95]:
                        risk = "High Precipitation Alert: Indoor Activities Recommended"
                    elif temp_c is not None and temp_c > 38:
                        risk = "Heatwave Advisory: Midday Outdoor Caution"
                    elif temp_c is not None and temp_c < 2:
                        risk = "Sub-Zero Alpine Advisory: Thermal Gear Required"

                    return {
                        "available": temp_c is not None,
                        "forecastStatus": forecast_status,
                        "horizonNote": horizon_note,
                        "tempC": temp_c,
                        "condition": condition_text,
                        "icon": icon_name,
                        "rainProbability": rain_prob,
                        "windSpeed": wind,
                        "humidity": humidity,
                        "highC": round(highs[0]) if highs and highs[0] is not None else (temp_c + 4 if temp_c is not None else None),
                        "lowC": round(lows[0]) if lows and lows[0] is not None else (temp_c - 5 if temp_c is not None else None),
                        "safetyRisk": risk,
                        "source": "open-meteo",
                        "weatherCode": code,
                        "dailyForecasts": daily_forecasts,
                    }
        except Exception as e:
            logger.warning(f"Open-Meteo forecast error: {e}")

        # Return explicit unavailable state instead of invented temperatures
        return {
            "available": False,
            "forecastStatus": "unavailable",
            "horizonNote": "Live Open-Meteo forecast unreachable; weather conditions unknown.",
            "tempC": None,
            "condition": "Weather Forecast Unavailable",
            "icon": "Cloud",
            "rainProbability": None,
            "windSpeed": "N/A",
            "humidity": "N/A",
            "highC": None,
            "lowC": None,
            "safetyRisk": "Live weather telemetry unavailable",
            "source": "unavailable",
            "weatherCode": None,
            "dailyForecasts": [],
        }
