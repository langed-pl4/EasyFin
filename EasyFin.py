import yfinance as yf
from datetime import datetime, timedelta

# ===== CORES PARA O TERMINAL =====
class Colors:
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    RESET = "\033[0m"

# =========================
# CONFIGURAÇÃO DOS ATIVOS
# =========================
ASSETS = {
    # ===== BANCOS / HOLDINGS =====
    "BBAS3.SA": {"name": "Banco do Brasil",   "min_yield": 0.09,  "max_drop": -0.15},
    "ITUB4.SA": {"name": "Itaú Unibanco",     "min_yield": 0.065, "max_drop": -0.10},
    "ITSA4.SA": {"name": "Itaúsa",            "min_yield": 0.06,  "max_drop": -0.10},

    # ===== SEGURADORAS =====
    "BBSE3.SA": {"name": "BB Seguridade",     "min_yield": 0.075, "max_drop": -0.10},
    "CXSE3.SA": {"name": "Caixa Seguridade",  "min_yield": 0.075, "max_drop": -0.10},

    # ===== ENERGIA ELÉTRICA =====
    "EGIE3.SA": {"name": "Engie Brasil",      "min_yield": 0.075, "max_drop": -0.10},
    "TAEE11.SA":{"name": "Taesa",             "min_yield": 0.09,  "max_drop": -0.12},
    "CMIG4.SA": {"name": "Cemig",             "min_yield": 0.08,  "max_drop": -0.15},

    # ===== SANEAMENTO =====
    "SAPR11.SA":{"name": "Sanepar",           "min_yield": 0.07,  "max_drop": -0.10},

    # ===== COMMODITIES / VALUE =====
    "PETR4.SA": {"name": "Petrobras",         "min_yield": 0.10,  "max_drop": -0.15},
    "PRIO3.SA": {"name": "PRIO",              "min_yield": 0.00,  "max_drop": -0.15},
    "CSAN3.SA": {"name": "Cosan",             "min_yield": 0.00,  "max_drop": -0.20},
}

LOOKBACK_DAYS = 200

# =========================
# FUNÇÕES
# =========================
def dividend_yield_ttm(ticker, price):
    divs = ticker.dividends
    if divs.empty or price <= 0:
        return 0.0

    # 🔧 remove timezone do índice (corrige erro tz-aware vs tz-naive)
    divs.index = divs.index.tz_localize(None)

    cutoff = datetime.now() - timedelta(days=365)
    last_12m = divs[divs.index >= cutoff]

    return last_12m.sum() / price if not last_12m.empty else 0.0


def analyze_asset(symbol, config):
    t = yf.Ticker(symbol)
    hist = t.history(period=f"{LOOKBACK_DAYS}d")

    if hist.empty:
        return None

    price = hist["Close"].iloc[-1]
    ma120 = hist["Close"].tail(120).mean()
    drop_vs_ma = (price / ma120) - 1

    dy = dividend_yield_ttm(t, price)

    yield_signal = dy >= config["min_yield"]
    drop_signal  = drop_vs_ma <= config["max_drop"]

# ===== CLASSIFICAÇÃO DA ZONA =====
    if yield_signal and drop_signal:
        zone = "🟢 ZONA ÓTIMA DE COMPRA"
        status = f"{Colors.GREEN}✅✅ COMPRAR FORTE{Colors.RESET}"
    elif yield_signal or drop_signal:
        zone = "🟡 ZONA BOA DE COMPRA"
        status = f"{Colors.GREEN}✅ COMPRAR{Colors.RESET}"
    elif drop_vs_ma > 0.05:
        zone = "🔴 ZONA ESTICADA"
        status = f"{Colors.RED}❌ EVITAR COMPRA{Colors.RESET}"
    else:
        zone = "⚪ ZONA NEUTRA"
        status = f"{Colors.YELLOW}⏸️ AGUARDAR{Colors.RESET}"


    return {
        "name": config["name"],
        "price": price,
        "dy": dy,
        "drop": drop_vs_ma,
        "zone": zone,
        "status": status
    }


# =========================
# EXECUÇÃO
# =========================
print("\n📊 RELATÓRIO DE OPORTUNIDADE – AÇÕES DE DIVIDENDOS")
print("=" * 55)

for symbol, config in ASSETS.items():
    result = analyze_asset(symbol, config)

    if result is None:
        print(f"\n{symbol} – erro ao carregar dados.")
        continue


    print(f"\n🔹 {result['name']} ({symbol})")
    print(f"Preço atual: R$ {result['price']:.2f}")
    print(f"Dividend Yield (TTM): {result['dy']*100:.2f}%")
    print(f"Distância vs MA120: {result['drop']*100:.2f}%")
    print(f"Zona: {result['zone']}")
    print(f"👉 DECISÃO: {result['status']}")


print("\nLegenda:")
print("✅✅ COMPRAR FORTE → aumentar aporte")
print("✅ COMPRAR       → aporte normal")
print("⏸️ AGUARDAR      → não aportar agora")
print("=" * 55)