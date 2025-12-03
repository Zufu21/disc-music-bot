import os
import discord
from discord.ext import commands
from discord.ui import Button, View
import yt_dlp as youtube_dl
from flask import Flask, redirect, request, session, url_for, render_template_string
import requests
import threading

# ------------------ Bot Setup ------------------ #
intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix='/', intents=intents)

YTDL_OPTIONS = {'format': 'bestaudio/best','noplaylist': True}
FFMPEG_OPTIONS = {'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5','options': '-vn'}
queues: dict[int, list[str]] = {}

@bot.command()
async def join(ctx: commands.Context):
    if ctx.author.voice:
        channel = ctx.author.voice.channel
        await channel.connect()
        await ctx.send("Joined your voice channel!")
    else:
        await ctx.send("You are not in a voice channel!")

@bot.command()
async def leave(ctx: commands.Context):
    if ctx.voice_client:
        await ctx.voice_client.disconnect()
        await ctx.send("Left the voice channel!")
    else:
        await ctx.send("I'm not in a voice channel!")

@bot.command()
async def play(ctx: commands.Context, *, url: str):
    server_id = ctx.guild.id
    if server_id not in queues:
        queues[server_id] = []
    queues[server_id].append(url)
    await ctx.send(f"Added to queue: {url}")
    if not ctx.voice_client.is_playing():
        await play_next(ctx)

async def play_next(ctx: commands.Context):
    server_id = ctx.guild.id
    if queues[server_id]:
        url = queues[server_id].pop(0)
        ytdl = youtube_dl.YoutubeDL(YTDL_OPTIONS)
        info = ytdl.extract_info(url, download=False)
        url2 = info['url']
        source = await discord.FFmpegOpusAudio.from_probe(url2, **FFMPEG_OPTIONS)
        ctx.voice_client.play(source, after=lambda e: bot.loop.create_task(play_next(ctx)))
        await ctx.send(f"Now playing: {url}")
        msg = await ctx.send("Controls: ⏯ ⏭ ⏹")
        for emoji in ("⏯", "⏭", "⏹"):
            await msg.add_reaction(emoji)

@bot.command()
async def skip(ctx: commands.Context):
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.stop()
        await ctx.send("Skipped current song!")

@bot.command()
async def pause(ctx: commands.Context):
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.pause()
        await ctx.send("Paused!")

@bot.command()
async def resume(ctx: commands.Context):
    if ctx.voice_client and ctx.voice_client.is_paused():
        ctx.voice_client.resume()
        await ctx.send("Resumed!")

@bot.command()
async def stop(ctx: commands.Context):
    if ctx.voice_client:
        ctx.voice_client.stop()
        await ctx.send("Stopped playback!")

# ------------------ Flask Dashboard ------------------ #
app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET", "supersecret")

CLIENT_ID = os.environ.get("CLIENT_ID")
CLIENT_SECRET = os.environ.get("CLIENT_SECRET")
REDIRECT_URI = os.environ.get("REDIRECT_URI")

@app.route("/")
def index():
    if "token" in session:
        headers = {"Authorization": f"Bearer {session['token']}"}
        user = requests.get("https://discord.com/api/users/@me", headers=headers).json()
        return render_template_string("<h2>Welcome, {{name}}!</h2><p>Server Admin Dashboard</p>", name=user.get("username"))
    else:
        return '<a href="/login">Login with Discord</a>'

@app.route("/login")
def login():
    discord_login_url = (
        f"https://discord.com/api/oauth2/authorize?client_id={CLIENT_ID}"
        f"&redirect_uri={REDIRECT_URI}&response_type=code&scope=identify%20guilds"
    )
    return redirect(discord_login_url)

@app.route("/callback")
def callback():
    code = request.args.get("code")
    data = {
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": REDIRECT_URI,
        "scope": "identify guilds"
    }
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    r = requests.post("https://discord.com/api/oauth2/token", data=data, headers=headers)
    r.raise_for_status()
    token = r.json()["access_token"]
    session["token"] = token
    return redirect(url_for("index"))

# ------------------ Run Bot + Flask ------------------ #
if __name__ == "__main__":
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=5000)).start()
    bot.run(os.environ.get("DISCORD_TOKEN"))
