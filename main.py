import os
import discord
from discord.ext import commands
from discord.ui import View, Button
import yt_dlp
import uuid
import asyncio 

TOKEN = os.getenv("DISCORD_TOKEN")

intents = discord.Intents.default()
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)

players = {}

class Track:
    def __init__(self, title, file_path):
        self.title = title
        self.file_path = file_path

class GuildMusicPlayer:
    def __init__(self, guild):
        self.guild = guild
        self.queue = []
        self.current = None
        self.voice_client = None
        self.current_message_play = None

    async def update_status(selft, title=None):
        if title:
            activity = discord.Activity(
                type=discord.ActivityType.listening,
                name=f"▶ {title}"
            )
        else:
            activity = discord.Activity(
                type=discord.ActivityType.watching,
                name="!play url"
            )
        await bot.change_presence(activity=activity)

    async def join(self, channel):
        if self.voice_client is None:
            self.voice_client = await channel.connect()
    
    async def add_link(self, url, ctx):
        message = await ctx.reply(f"Обрабатываю ... ")

        with yt_dlp.YoutubeDL({"quiet": True, "ignoreerrors": True,}) as ydl:
            info = ydl.extract_info(url, download=False)

            if "entries" in info:
                count_added = await self.download_playlist(url, ctx)
                await ctx.send(f"➕ Добавлено в очередь {count_added} треков.")
            else:
                track = await asyncio.to_thread(lambda: asyncio.run(self.download_track(url)))
                if track is None:
                    return
                self.queue.append(track)
                await message.edit(content=f"➕ Добавлено в очередь")

                if not self.voice_client.is_playing() and not self.voice_client.is_paused():
                    await self.play_next(ctx)

    async def download_playlist(self, playlist_url, ctx):
        ydl_opts = {"extract_flat": True, "quiet": True, "noprogress": True}

        def extract_playlist():
            with yt_dlp.YoutubeDL({"quiet": True, "extract_flat": True, "force_generic_extractor": True,}) as ydl:
                return ydl.extract_info(playlist_url, download=False)

        info = await asyncio.to_thread(extract_playlist)

        entries = info.get("entries")
        if not entries:
            await ctx.send("❌ Не удалось найти видео в плейлисте.")
            return 0
        
        added_count = 0
        for entry in entries:
            # Берем ссылку на видео
            video_url = f"https://www.youtube.com/watch?v={entry['id']}"
            # track = self.download_track(video_url)
            try:
                track = await asyncio.to_thread(lambda: asyncio.run(self.download_track(video_url)))
                if track:
                    self.queue.append(track)
                    added_count += 1
            except Exception as e:
                print("Ошибка загрузки видео:", e)
            
            if not self.voice_client.is_playing() and not self.voice_client.is_paused():
                await self.play_next(ctx)

        return added_count

        
    async def download_track(self, url):
        file_id = str(uuid.uuid4())
        outtmpl = f"{CACHE_DIR}/{file_id}.%(ext)s"

        ydl_opts = {
            "format": "bestaudio/best",
            "outtmpl": outtmpl,
            "quiet": True,
            "noprogress": True,
            "noplaylist": True,
            "quiet": True,
        }

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                file_path = ydl.prepare_filename(info)
        except Exception as e:
            print("YT-DLP ERROR:", e)
            return None

        # file_path = os.path.join(CACHE_DIR, f"{file_id}.opus")
        return Track(info["title"], file_path)

    async def play_next(self, ctx):
        if self.current_message_play:
            await self.current_message_play.delete()
            self.current_message_play = None

        if not self.queue:
            self.current = None
            await self.update_status(None)
            return

        self.current = self.queue.pop(0)
        source = discord.FFmpegPCMAudio(self.current.file_path)

        view = PlayerControls(self)
        self.current_message_play = await ctx.send(f"🎶 Сейчас играет: **{self.current.title}**", view=view)

        print(f"Play {self.current.title}")

        def after_play(error):
            try:
                os.remove(self.current.file_path)
            except:
                pass
            asyncio.run_coroutine_threadsafe(self.play_next(ctx), bot.loop)

        self.voice_client.play(source, after=after_play)
        await self.update_status(self.current.title)

    def skip(self):
        if self.voice_client and self.voice_client.is_playing():
            self.voice_client.stop()

    def pause(self):
        if self.voice_client and self.voice_client.is_playing():
            self.voice_client.pause()

    def resume(self):
        if self.voice_client and self.voice_client.is_paused():
            self.voice_client.resume()


class PlayerControls(View):
    def __init__(self, player):
        super().__init__(timeout=None)
        self.player = player

    @discord.ui.button(label="⏯ Пауза/Продолжить", style=discord.ButtonStyle.primary)
    async def pause_resume(self, interaction: discord.Interaction, button: Button):
        if self.player.voice_client.is_playing():
            self.player.pause()
            await interaction.response.send_message("⏸ Пауза", ephemeral=True)
        else:
            self.player.resume()
            await interaction.response.send_message("▶ Продолжено", ephemeral=True)

        # if self.player.current:
            # await update_status(self.player.current.title)

    @discord.ui.button(label="⏭ Пропустить", style=discord.ButtonStyle.danger)
    async def skip_button(self, interaction: discord.Interaction, button: Button):
        self.player.skip()
        await interaction.response.send_message("⏭ Трек пропущен", ephemeral=True)


CACHE_DIR = "cache"
os.makedirs(CACHE_DIR, exist_ok=True)

def cleanup_old_files():
    for f in os.listdir(CACHE_DIR):
        path = os.path.join(CACHE_DIR, f)
        try:
            os.remove(path)
        except:
            pass

# @bot.command()
# async def join(ctx):
#     print('Join command')
#     if ctx.author.voice is None:
#         print('Join error')
#         return await ctx.send("Ты должен быть в голосовом канале!")
        
#     await ctx.author.voice.channel.connect()


@bot.command()
async def leave(ctx):
    print('leave command')
    guild_id = ctx.guild.id
    if guild_id in players:
        player = players[guild_id]
        if player.voice_client:
            player.voice_client.stop()
            await player.voice_client.disconnect()
        players.pop(guild_id)
    # if ctx.voice_client:
    #     await ctx.voice_client.disconnect()
    # cleanup_old_files()


@bot.command()
async def play(ctx, *urls):
    print('Play command')
    if ctx.author.voice is None:
        return await ctx.send("Ты должен быть в голосовом канале!")

    guild_id = ctx.guild.id
    if guild_id not in players:
        players[guild_id] = GuildMusicPlayer(ctx.guild)

    await players[guild_id].join(ctx.author.voice.channel)

    added = 0
    for url in urls:
        await players[guild_id].add_link(url, ctx)
        added += 1
    await ctx.send(f"➕ Добавлено в очередь: **{added} треков**")

    
@bot.command()
async def pause(ctx):
    guild_id = ctx.guild.id
    player = players.get(guild_id)
    if player:
        player.pause()
        await ctx.send("⏸ Пауза")


@bot.command()
async def skip(ctx):
    guild_id = ctx.guild.id
    player = players.get(guild_id)
    if player:
        player.skip()
        await ctx.send("⏭ Пропущено")

@bot.command()
async def resume(ctx):
    guild_id = ctx.guild.id
    player = players.get(guild_id)
    if player:
        player.resume()
        await ctx.send("▶ Продолжено")

@bot.command()
async def stop(ctx):
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.stop()
        await ctx.send("⏹ Музыка остановлена.")

@bot.command()
async def queue(ctx):
    guild_id = ctx.guild.id
    player = players.get(guild_id)
    if not player or not player.queue:
        return await ctx.send("📭 Очередь пуста.")

    msg = ''

    if player.current:
        msg += f"🎶 Сейчас играет: **{player.current.title}**\n\n"

    msg += "📜 **Текущая очередь:**\n"
    for i, t in enumerate(player.queue, 1):
        msg += f"{i}. {t.title}\n"

    await ctx.send(msg)

bot.run(TOKEN)