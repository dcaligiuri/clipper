import os
import httpx
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api.proxies import WebshareProxyConfig
import datetime

app = FastAPI()

@app.get("/", response_class=HTMLResponse)
async def form_get():
   return """
   <html>
       <body>
           <form action="/submit" method="post">
               <input type="text" name="user_input" />
               <input type="submit" value="Submit" />
           </form>
       </body>
   </html>
   """

@app.post("/submit", response_class=HTMLResponse)
async def form_post(user_input: str = Form(...)):
   # Extract video ID from YouTube link
   import re
   transcriptString = ""
   match = re.search(r"v=([\w-]+)", user_input)
   video_id = match.group(1) if match else user_input
   try:
       yt_api = YouTubeTranscriptApi(
           proxy_config=WebshareProxyConfig(
               proxy_username = os.getenv("PROXY_USERNAME"),
               proxy_password = os.getenv("PROXY_PASSWORD")
           )
       )
       transcript = yt_api.fetch(video_id)
       for entry in transcript:
           transcriptString += str(datetime.timedelta(seconds=int(entry.start))) + " " + entry.text + " "
   except Exception as e:
       return f"<html><body><h2>Error:</h2><p>{str(e)}</p></body></html>"

   prompt = "what are the funny or weird moments in the following video transcript? include a short summary for why its funny or weird. format each moment like this |{timestamp} {text} {summary}|" + transcriptString

   api_key = os.getenv("OPENAI_API_KEY")
   if not api_key:
       return "<html><body><h2>Error:</h2><p>OPENAI_API_KEY not set in environment.</p></body></html>"
   headers = {
       "Authorization": f"Bearer {api_key}",
       "Content-Type": "application/json"
   }
   data = {
       "model": "gpt-5-nano",
       "messages": [
           {"role": "user", "content": prompt}
       ]
   }
   try:
       async with httpx.AsyncClient(timeout=180) as client:
           response = await client.post(
               "https://api.openai.com/v1/chat/completions",
               headers=headers,
               json=data
           )

       response.raise_for_status()
       result_json = response.json()
       chat_response = result_json["choices"][0]["message"]["content"]

       parsed_response = [line for line in chat_response.split("|") if line.strip()]

       html_lines = ""
       for line in parsed_response:
           line = line.strip()
           print(line)
           # Try to extract timestamp at the start of the line (e.g., '0:01 funny moment')
           ts_match = re.match(r"^(\d{1,2}:\d{2}(?::\d{2})?)\s+(.*)", line)
           if ts_match:
               ts_str = ts_match.group(1)
               # Convert timestamp to seconds
               parts = [int(p) for p in ts_str.split(":")]
               if len(parts) == 3:
                   seconds = parts[0]*3600 + parts[1]*60 + parts[2]
               elif len(parts) == 2:
                   seconds = parts[0]*60 + parts[1]
               else:
                   seconds = parts[0]
               # Remove timestamp from line for display
               display_text = line[len(ts_str):].strip()
               # Build YouTube link for timestamp
               video_id_match = re.search(r"(?:v=|youtu.be/)([\w-]+)", user_input)
               video_id = video_id_match.group(1) if video_id_match else ""
               if "watch?v=" in user_input:
                   link = f"https://www.youtube.com/watch?v={video_id}&t={seconds}s"
               elif "youtu.be/" in user_input:
                   link = f"https://youtu.be/{video_id}?t={seconds}s"
               else:
                   link = user_input
                  
               html_lines += f'<a href="{link}" target="_blank">{ts_str}</a> {display_text}<br>'
           else:
               html_lines += line + "<br>"
       return f"<html><body><h2>Results: </h2><p>{html_lines}</p></body></html>"


   except Exception as e:
       return f"<html><body><h2>Error:</h2><p>{str(e)}</p></body></html>"