import random

LAST_NAMES = ["佐藤", "鈴木", "高橋", "田中", "伊藤", "渡辺", "山本", "中村", "小林", "加藤", "吉田", "山田", "佐々木", "山口", "松本", "井上", "木村", "林", "斎藤", "清水", "森", "池田", "橋本", "阿部", "石川", "山崎", "中島", "前田", "藤田", "小川"]
FIRST_NAMES = ["翔太", "蓮", "陽翔", "湊", "大翔", "悠真", "陽向", "樹", "大和", "悠人", "健太", "拓海", "直樹", "大輔", "誠", "翼", "岬", "亮", "達也", "和也", "陸", "海斗", "颯太", "凛", "律", "朝陽", "新", "暖", "結翔", "蒼"]
POSITIONS = ["GK", "DF", "MF", "FW"]

FORMATIONS = {
    "4-4-2": {"GK": 1, "DF": 4, "MF": 4, "FW": 2},
    "4-3-3": {"GK": 1, "DF": 4, "MF": 3, "FW": 3},
    "3-5-2": {"GK": 1, "DF": 3, "MF": 5, "FW": 2},
}

def generate_player_name():
    return f"{random.choice(LAST_NAMES)} {random.choice(FIRST_NAMES)}"

def generate_initial_squad():
    """新規クラブ作成時の初期14名（スタメン11＋控え3）を生成"""
    squad = []
    # スタメン11名 (4-4-2基準: GK1, DF4, MF4, FW2)
    starter_reqs = [("GK", 1), ("DF", 4), ("MF", 4), ("FW", 2)]
    for pos, count in starter_reqs:
        for _ in range(count):
            squad.append({
                "name": generate_player_name(),
                "pos": pos,
                "ovr": random.randint(52, 62),
                "is_starter": 1
            })
    # 控え3名
    for pos in ["DF", "MF", "FW"]:
        squad.append({
            "name": generate_player_name(),
            "pos": pos,
            "ovr": random.randint(48, 58),
            "is_starter": 0
        })
    return squad

def generate_market_for_user():
    """個別市場のラインナップ生成（フリー4名＋通常6名）"""
    market = []
    # フリー移籍枠（4名：10%の確率で掘り出し物OVR 73〜82）
    for _ in range(4):
        is_gem = random.random() < 0.10
        ovr = random.randint(73, 82) if is_gem else random.randint(48, 63)
        market.append({
            "name": generate_player_name(),
            "pos": random.choice(POSITIONS),
            "ovr": ovr,
            "price": 0,
            "is_free_slot": 1
        })
    # 通常市場枠（6名：調整済みの低価格設定）
    for _ in range(6):
        ovr = random.randint(58, 84)
        # 価格計算（万円単位）
        base_price = int(((ovr - 45) ** 1.65) * 8)
        price = max(300, (base_price // 50) * 50)
        market.append({
            "name": generate_player_name(),
            "pos": random.choice(POSITIONS),
            "ovr": ovr,
            "price": price,
            "is_free_slot": 0
        })
    return market

def calculate_team_strength(players, tactic):
    """スタメン11人の総合力＋戦術補正を計算"""
    starters = [p for p in players if p["is_starter"] == 1]
    if not starters:
        return 50.0
    avg_ovr = sum(p["ovr"] for p in starters) / len(starters)
    # 11人に満たない場合はペナルティ
    if len(starters) < 11:
        avg_ovr *= (len(starters) / 11.0)
    return avg_ovr

def simulate_match(home_name, home_players, home_tactic, away_name, away_players, away_tactic):
    """2チーム間の試合をシミュレートし、スコアとダイジェストログを返す"""
    h_str = calculate_team_strength(home_players, home_tactic)
    a_str = calculate_team_strength(away_players, away_tactic)

    # 戦術相性ボーナス（ポゼッション > カウンター > ハイプレス > ポゼッション）
    advantage = {
        ("possession", "counter"): 2.5,
        ("counter", "highpress"): 2.5,
        ("highpress", "possession"): 2.5,
    }
    h_str += advantage.get((home_tactic, away_tactic), 0)
    a_str += advantage.get((away_tactic, home_tactic), 0)
    # ホームアドバンテージ
    h_str += 1.5

    # 期待ゴール数算出
    diff = (h_str - a_str) * 0.08
    h_exp = max(0.2, 1.35 + diff)
    a_exp = max(0.2, 1.25 - diff)

    def sample_goals(lam):
        goals = 0
        for _ in range(6):
            if random.random() < (lam / 6.0):
                goals += 1
        return goals

    h_goals = sample_goals(h_exp)
    a_goals = sample_goals(a_exp)

    # 簡易テキスト速報生成
    logs = [f"キックオフ！ {home_name} vs {away_name}"]
    events = []
    h_scorers = [p["name"] for p in home_players if p["is_starter"] == 1 and p["pos"] != "GK"] or ["オウンゴール"]
    a_scorers = [p["name"] for p in away_players if p["is_starter"] == 1 and p["pos"] != "GK"] or ["オウンゴール"]

    for _ in range(h_goals):
        minute = random.randint(3, 89)
        events.append((minute, f"⚽ {minute}分：【{home_name}】{random.choice(h_scorers)} がゴール！"))
    for _ in range(a_goals):
        minute = random.randint(3, 89)
        events.append((minute, f"⚽ {minute}分：【{away_name}】{random.choice(a_scorers)} がゴール！"))

    events.sort(key=lambda x: x[0])
    for _, msg in events:
        logs.append(msg)
    logs.append(f"試合終了！ {home_name} {h_goals} - {a_goals} {away_name}")

    return h_goals, a_goals, "\n".join(logs)

