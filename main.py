import asyncio, io, random, re
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import BufferedInputFile
from PIL import Image, ImageDraw

# --- НАСТРОЙКИ ---
API_TOKEN = 'ВАШ_ТОКЕН'
SIZE, CELL, MARGIN = 10, 40, 40
SHIPS_CONFIG = [4, 3, 3, 2, 2, 2, 1, 1, 1, 1]
LETTERS = "ABCDEFGHIJ"

bot = Bot(token=API_TOKEN)
dp = Dispatcher()
games = {}

class SeaBattle:
    def __init__(self):
        # Список сетов, где каждый сет - это отдельный корабль
        self.player_ships_list = self.generate_fleet()
        self.bot_ships_list = self.generate_fleet()
        
        # Плоские сеты всех палуб для быстрой проверки попадания
        self.player_all_pails = set().union(*self.player_ships_list)
        self.bot_all_pails = set().union(*self.bot_ships_list)

        self.player_hits, self.player_misses = set(), set()
        self.bot_hits, self.bot_misses = set(), set()

    def generate_fleet(self):
        fleet, occupied = [], set()
        for s_len in SHIPS_CONFIG:
            placed = False
            while not placed:
                h = random.choice([True, False])
                x = random.randint(0, SIZE-(s_len if h else 1))
                y = random.randint(0, SIZE-(1 if h else s_len))
                new_s = set((x+i, y) if h else (x, y+i) for i in range(s_len))
                if not any((nx, ny) in occupied for nx, ny in new_s):
                    fleet.append(new_s)
                    for sx, sy in new_s:
                        for dx in range(-1, 2):
                            for dy in range(-1, 2):
                                occupied.add((sx+dx, sy+dy))
                    placed = True
        return fleet

    def auto_fill_around(self, ship_set, is_bot_field=True):
        """Закрашивает клетки вокруг потопленного корабля"""
        misses = self.player_misses if is_bot_field else self.bot_misses
        for (sx, sy) in ship_set:
            for dx in range(-1, 2):
                for dy in range(-1, 2):
                    nx, ny = sx + dx, sy + dy
                    if 0 <= nx < SIZE and 0 <= ny < SIZE and (nx, ny) not in ship_set:
                        misses.add((nx, ny))

    def process_shot(self, x, y, is_player_shooting=True):
        """Логика выстрела с проверкой на уничтожение"""
        ships_list = self.bot_ships_list if is_player_shooting else self.player_ships_list
        hits = self.player_hits if is_player_shooting else self.bot_hits
        misses = self.player_misses if is_player_shooting else self.bot_misses
        all_pails = self.bot_all_pails if is_player_shooting else self.player_all_pails

        if (x, y) in all_pails:
            hits.add((x, y))
            # Проверяем, уничтожен ли корабль полностью
            for ship in ships_list:
                if (x, y) in ship:
                    if ship.issubset(hits):
                        self.auto_fill_around(ship, is_player_shooting)
                        return "УБИЛ!"
            return "ПОПАЛ!"
        else:
            misses.add((x, y))
            return "МИМО"

    def draw_single_board(self, draw_obj, offset_x, board_type="bot"):
        img_s = SIZE * CELL + MARGIN
        for i in range(SIZE + 1):
            draw_obj.line([(offset_x+MARGIN, MARGIN+i*CELL), (offset_x+MARGIN+SIZE*CELL, MARGIN+i*CELL)], fill='black')
            draw_obj.line([(offset_x+MARGIN+i*CELL, MARGIN), (offset_x+MARGIN+i*CELL, MARGIN+SIZE*CELL)], fill='black')
            if i < SIZE:
                draw_obj.text((offset_x+MARGIN+i*CELL+15, 10), LETTERS[i], fill='black')
                draw_obj.text((offset_x+10, MARGIN+i*CELL+15), str(i+1), fill='black')

        hits = self.player_hits if board_type == "bot" else self.bot_hits
        misses = self.player_misses if board_type == "bot" else self.bot_misses

        for (x,y) in misses:
            draw_obj.ellipse([offset_x+MARGIN+x*CELL+15, MARGIN+y*CELL+15, offset_x+MARGIN+x*CELL+25, MARGIN+y*CELL+25], fill='blue')
        for (x,y) in hits: 
            draw_obj.line([(offset_x+MARGIN+x*CELL+5, MARGIN+y*CELL+5), (offset_x+MARGIN+x*CELL+35, MARGIN+y*CELL+35)], fill='red', width=3)
            draw_obj.line([(offset_x+MARGIN+x*CELL+35, MARGIN+y*CELL+5), (offset_x+MARGIN+x*CELL+5, MARGIN+y*CELL+35)], fill='red', width=3)
        
        if board_type == "player":
            for (x,y) in self.player_all_pails:
                outline = 'red' if (x,y) in self.bot_hits else 'green'
                draw_obj.rectangle([offset_x+MARGIN+x*CELL+5, MARGIN+y*CELL+5, offset_x+MARGIN+x*CELL+35, MARGIN+y*CELL+35], outline=outline, width=2)

    def get_full_image(self):
        bw = SIZE * CELL + MARGIN
        img = Image.new('RGB', (bw*2+20, bw+40), '#FFFFFF')
        draw = ImageDraw.Draw(img)
        draw.text((MARGIN, bw+5), "ENEMY (TARGET)", fill='black')
        self.draw_single_board(draw, 0, "bot")
        draw.text((bw+20+MARGIN, bw+5), "YOU (DEFENSE)", fill='black')
        self.draw_single_board(draw, bw+20, "player")
        buf = io.BytesIO(); img.save(buf, format='PNG')
        return buf.getvalue()

@dp.message(Command("start"))
async def start(message: types.Message):
    games[message.chat.id] = SeaBattle()
    await message.answer_photo(BufferedInputFile(games[message.chat.id].get_full_image(), filename="g.png"), caption="Бой начался! Ход: A1")

@dp.message(F.text)
async def handle(message: types.Message):
    game = games.get(message.chat.id)
    if not game: return
    match = re.match(r"([a-jA-J])(\d+)", message.text.strip())
    if not match: return
    
    x, y = LETTERS.find(match.group(1).upper()), int(match.group(2)) - 1
    if not (0 <= x < 10 and 0 <= y < 10) or (x,y) in (game.player_hits | game.player_misses): return

    # Ход игрока
    res_player = game.process_shot(x, y, True)
    
    # Ход бота (если игрок не победил)
    if len(game.player_hits) < 20:
        while True:
            bx, by = random.randint(0,9), random.randint(0,9)
            if (bx, by) not in (game.bot_hits | game.bot_misses):
                res_bot = game.process_shot(bx, by, False)
                break
    
    photo = BufferedInputFile(game.get_full_image(), filename="g.png")
    if len(game.player_hits) == 20:
        await message.answer_photo(photo, caption="ПОБЕДА! Вы потопили флот!")
        del games[message.chat.id]
    elif len(game.bot_hits) == 20:
        await message.answer_photo(photo, caption="ПРОИГРЫШ! Бот оказался сильнее.")
        del games[message.chat.id]
    else:
        await message.answer_photo(photo, caption=f"Вы: {res_player} | Бот: {res_bot} ({LETTERS[bx]}{by+1})")

async def main(): await dp.start_polling(bot)
if __name__ == "__main__": asyncio.run(main())
