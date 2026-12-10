import random

LAST_NAMES = [
    "佐藤", "鈴木", "高橋", "田中", "伊藤", "渡辺", "山本", "中村", "小林", "加藤",
    "吉田", "山田", "佐々木", "山口", "松本", "井上", "木村", "林", "斎藤", "清水",
    "森", "池田", "橋本", "阿部", "石川", "山崎", "中島", "前田", "藤田", "小川",
    "岡田", "後藤", "長谷川", "村上", "近藤", "石井", "斉藤", "坂本", "遠藤", "青木",
    "藤井", "西村", "福田", "太田", "三浦", "藤原", "岡本", "松田", "中川", "中野",
    "原田", "小野", "田村", "竹内", "金子", "和田", "中山", "石田", "上田", "森田",
    "原", "柴田", "酒井", "工藤", "横山", "宮崎", "宮本", "内田", "高木", "安藤",
    "谷口", "大野", "丸山", "今井", "高田", "藤本", "武田", "村田", "上野", "杉山",
    "増田", "平野", "大塚", "千葉", "久保", "松井", "小島", "渡部", "岩崎", "佐野",
    "木下", "野口", "松尾", "菊地", "野村", "新井", "渡邉", "杉本", "大西", "古川"
]

FIRST_NAMES = [
    "翔太", "蓮", "陽翔", "湊", "大翔", "悠真", "陽向", "樹", "大和", "悠人",
    "健太", "拓海", "直樹", "大輔", "誠", "翼", "岬", "亮", "達也", "和也",
    "陸", "海斗", "颯太", "凛", "律", "朝陽", "新", "暖", "結翔", "蒼",
    "伊織", "湊斗", "碧", "陽太", "悠希", "晴翔", "瑛太", "隼人", "匠", "駿",
    "航", "涼太", "裕太", "智也", "翔", "剛", "健", "修平", "竜也", "純",
    "一樹", "浩二", "康平", "晃", "徹", "慎吾", "大地", "光", "司", "淳",
    "優斗", "颯", "怜", "慶", "悠斗", "朔", "奏汰", "凪", "琉生", "陽",
    "千尋", "北斗", "銀河", "玲央", "凱", "仁", "勇気", "将太", "貴大", "哲也",
    "崇", "英樹", "正樹", "博", "豊", "進", "聡", "学", "誠司", "俊介",
    "大樹", "祐介", "真司", "圭佑", "遼生", "春樹", "聡", "昌史", "龍斗", "竜也"
]

POSITIONS = ["GK", "CB", "SB", "DMF", "CMF", "SH", "IH", "OMF", "WG", "ST", "CF"]

# 既存データの旧ポジション（DF, MF, FW）を新ポジションへ読み替えるためのマップ
LEGACY_POS_MAP = {
    "DF": "CB",
    "MF": "CMF",
    "FW": "CF",
}

FORMATIONS = {
    "4-4-2": {
        "label": "4-4-2（フラット）",
        "slots": {"GK": 1, "SB": 2, "CB": 2, "SH": 2, "CMF": 2, "CF": 2},
    },
    "4-4-2-diamond": {
        "label": "4-4-2（ダイヤモンド）",
        "slots": {"GK": 1, "SB": 2, "CB": 2, "DMF": 1, "IH": 2, "OMF": 1, "ST": 1, "CF": 1},
    },
    "4-3-3": {
        "label": "4-3-3（WG型）",
        "slots": {"GK": 1, "SB": 2, "CB": 2, "DMF": 1, "IH": 2, "WG": 2, "CF": 1},
    },
    "4-2-3-1": {
        "label": "4-2-3-1（トップ下・ダブルボランチ）",
        "slots": {"GK": 1, "SB": 2, "CB": 2, "DMF": 2, "SH": 2, "OMF": 1, "CF": 1},
    },
    "4-1-2-1-2": {
        "label": "4-1-2-1-2（2トップ）",
        "slots": {"GK": 1, "SB": 2, "CB": 2, "DMF": 1, "CMF": 2, "OMF": 1, "ST": 2},
    },
    "3-5-2": {
        "label": "3-5-2（3バック）",
        "slots": {"GK": 1, "CB": 3, "DMF": 1, "SH": 2, "CMF": 2, "ST": 1, "CF": 1},
    },
    "3-4-2-1": {
        "label": "3-4-2-1（2シャドー）",
        "slots": {"GK": 1, "CB": 3, "DMF": 2, "SH": 2, "OMF": 2, "CF": 1},
    },
    "5-3-2": {
        "label": "5-3-2（堅守速攻）",
        "slots": {"GK": 1, "SB": 2, "CB": 3, "DMF": 1, "CMF": 2, "CF": 2},
    },
}


def normalize_pos(pos):
    return LEGACY_POS_MAP.get(pos, pos)


def generate_player_name():
    return f"{random.choice(LAST_NAMES)} {random.choice(FIRST_NAMES)}"


def generate_initial_squad():
    """新規クラブ作成時の初期16名（スタメン11＋控え5）を生成"""
    squad = []
    # スタメン11名 (4-4-2フラット基準)
    starter_reqs = [("GK", 1), ("SB", 2), ("CB", 2), ("SH", 2), ("CMF", 2), ("CF", 2)]
    for pos, count in starter_reqs:
        for _ in range(count):
            squad.append({
                "name": generate_player_name(),
                "pos": pos,
                "ovr": random.randint(52, 62),
                "is_starter": 1,
            })
    # 控え5名（多様なポジションからランダム選出）
    bench_pool = ["GK", "CB", "SB", "DMF", "CMF", "SH", "IH", "OMF", "WG", "ST", "CF"]
    for pos in random.sample(bench_pool, 5):
        squad.append({
            "name": generate_player_name(),
            "pos": pos,
            "ovr": random.randint(48, 58),
            "is_starter": 0,
        })
    return squad


def generate_market_for_user():
    """個別市場のラインナップ生成（フリー4名＋通常8名）"""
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
            "is_free_slot": 1,
        })
    # 通常市場枠（8名：多様なポジションが出やすいよう枠を拡大）
    for _ in range(8):
        ovr = random.randint(58, 84)
        base_price = int(((ovr - 45) ** 1.65) * 8)
        price = max(300, (base_price // 50) * 50)
        market.append({
            "name": generate_player_name(),
            "pos": random.choice(POSITIONS),
            "ovr": ovr,
            "price": price,
            "is_free_slot": 0,
        })
    return market


def calculate_team_strength(players, formation="4-4-2"):
    """スタメン11人の総合力＋フォーメーション適性ボーナスを計算"""
    starters = [p for p in players if p["is_starter"] == 1]
    if not starters:
        return 50.0

    avg_ovr = sum(p["ovr"] for p in starters) / len(starters)
    if len(starters) < 11:
        avg_ovr *= len(starters) / 11.0

    # 選択フォーメーションの要求ポジションとスタメンの一致度に応じて最大 +2.0 の連携ボーナス
    f_info = FORMATIONS.get(formation, FORMATIONS["4-4-2"])
    req_slots = f_info["slots"].copy()
    matched = 0
    for p in starters:
        p_pos = normalize_pos(p["pos"])
        if req_slots.get(p_pos, 0) > 0:
            req_slots[p_pos] -= 1
            matched += 1
    chemistry_bonus = (matched / 11.0) * 2.0

    return avg_ovr + chemistry_bonus


def simulate_match(
    home_name,
    home_players,
    home_tactic,
    away_name,
    away_players,
    away_tactic,
    home_formation="4-4-2",
    away_formation="4-4-2",
):
    """2チーム間の試合をシミュレートし、スコアとダイジェストログを返す"""
    h_str = calculate_team_strength(home_players, home_formation)
    a_str = calculate_team_strength(away_players, away_formation)

    # 戦術相性ボーナス（ポゼッション > カウンター > ハイプレス > ポゼッション）
    advantage = {
        ("possession", "counter"): 2.5,
        ("counter", "highpress"): 2.5,
        ("highpress", "possession"): 2.5,
    }
    h_str += advantage.get((home_tactic, away_tactic), 0)
    a_str += advantage.get((away_tactic, home_tactic), 0)
    h_str += 1.5  # ホームアドバンテージ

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

    # FW/OMF/WG/ST/CFが得点者に選ばれやすいように重み付け
    def pick_scorer(players):
        starters = [p for p in players if p["is_starter"] == 1 and normalize_pos(p["pos"]) != "GK"]
        if not starters:
            return "オウンゴール"
        weights = []
        for p in starters:
            pos = normalize_pos(p["pos"])
            if pos in ("CF", "ST", "WG"):
                weights.append(5)
            elif pos in ("OMF", "SH", "IH"):
                weights.append(3)
            else:
                weights.append(1)
        return random.choices(starters, weights=weights, k=1)[0]["name"]

    logs = [f"キックオフ！ {home_name} vs {away_name}"]
    events = []

    for _ in range(h_goals):
        minute = random.randint(3, 89)
        events.append((minute, f"⚽ {minute}分：【{home_name}】{pick_scorer(home_players)} がゴール！"))
    for _ in range(a_goals):
        minute = random.randint(3, 89)
        events.append((minute, f"⚽ {minute}分：【{away_name}】{pick_scorer(away_players)} がゴール！"))

    events.sort(key=lambda x: x[0])
    for _, msg in events:
        logs.append(msg)
    logs.append(f"試合終了！ {home_name} {h_goals} - {a_goals} {away_name}")

    return h_goals, a_goals, "\n".join(logs)
