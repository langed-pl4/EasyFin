import yfinance as yf
import pandas as pd
import numpy as np
import mplfinance as mpf

from datetime import datetime, timedelta


# ===== CORES PARA O TERMINAL =====
class Colors:
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    CYAN = "\033[96m"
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

# Mostrar padrões no relatório
SHOW_CANDLE_PATTERNS = True


# =========================
# FUNÇÕES
# =========================
def dividend_yield_ttm(ticker: yf.Ticker, price: float) -> float:
    """Dividend Yield dos últimos 12 meses (TTM)."""
    divs = ticker.dividends
    if divs is None or divs.empty or price <= 0:
        return 0.0

    # Remove timezone do índice (corrige erro tz-aware vs tz-naive)
    try:
        divs.index = divs.index.tz_localize(None)
    except Exception:
        pass

    cutoff = datetime.now() - timedelta(days=365)
    last_12m = divs[divs.index >= cutoff]
    return float(last_12m.sum() / price) if not last_12m.empty else 0.0


def classify_trend(ma20_last: float, ma50_last: float, ma120_last: float) -> str:
    if ma20_last > ma50_last > ma120_last:
        return "ALTA"
    if ma20_last < ma50_last < ma120_last:
        return "BAIXA"
    return "LATERAL"


# =========================
# CANDLESTICK PATTERNS (OBJETIVOS)
# =========================
def _candle_metrics(o, h, l, c):
    rng = max(h - l, 1e-9)
    body = abs(c - o)
    upper = h - max(o, c)
    lower = min(o, c) - l
    bullish = c > o
    bearish = c < o

    # classificação simples
    doji = body <= 0.10 * rng
    long_body = body >= 0.60 * rng
    small_body = body <= 0.30 * rng

    return {
        "range": rng,
        "body": body,
        "upper": upper,
        "lower": lower,
        "bullish": bullish,
        "bearish": bearish,
        "doji": doji,
        "long_body": long_body,
        "small_body": small_body
    }


def detect_candlestick_patterns(hist: pd.DataFrame):
    """
    Detecta padrões comuns com regras objetivas no(s) último(s) candle(s).
    Retorna:
      - patterns: lista de strings com padrões detectados
      - bias: score (positivo = bullish, negativo = bearish)
    """
    # precisamos pelo menos 2 candles (alguns usam 3)
    if hist is None or len(hist) < 3:
        return [], 0

    last3 = hist.tail(3)
    o1, h1, l1, c1 = last3.iloc[-3][["Open", "High", "Low", "Close"]]
    o2, h2, l2, c2 = last3.iloc[-2][["Open", "High", "Low", "Close"]]
    o3, h3, l3, c3 = last3.iloc[-1][["Open", "High", "Low", "Close"]]

    m1 = _candle_metrics(o1, h1, l1, c1)
    m2 = _candle_metrics(o2, h2, l2, c2)
    m3 = _candle_metrics(o3, h3, l3, c3)

    patterns = []
    bias = 0

    # --- DOJI (indecisão)
    if m3["doji"]:
        patterns.append("Doji (indecisão)")
        # Doji sozinho não é bullish nem bearish; depende do contexto.
        # bias não altera.

    # --- MARTELO (hammer) - possível reversão bullish
    # corpo pequeno perto do topo + sombra inferior >= 2x corpo + sombra superior pequena
    hammer = (m3["small_body"] and (m3["lower"] >= 2 * m3["body"]) and (m3["upper"] <= 0.25 * m3["body"] + 1e-9))
    if hammer:
        patterns.append("Martelo (reversão bullish)")
        bias += 2

    # --- ESTRELA CADENTE (shooting star) - possível reversão bearish
    shooting_star = (m3["small_body"] and (m3["upper"] >= 2 * m3["body"]) and (m3["lower"] <= 0.25 * m3["body"] + 1e-9))
    if shooting_star:
        patterns.append("Estrela Cadente (reversão bearish)")
        bias -= 2

    # --- ENGOLFO (engulfing) - reversão forte
    # Bullish engulfing: candle 2 bearish, candle 3 bullish e corpo 3 engole corpo 2
    bullish_engulf = (m2["bearish"] and m3["bullish"] and (c3 >= o2) and (o3 <= c2))
    if bullish_engulf:
        patterns.append("Engolfo de Alta (bullish engulfing)")
        bias += 3

    # Bearish engulfing: candle 2 bullish, candle 3 bearish e corpo 3 engole corpo 2
    bearish_engulf = (m2["bullish"] and m3["bearish"] and (c3 <= o2) and (o3 >= c2))
    if bearish_engulf:
        patterns.append("Engolfo de Baixa (bearish engulfing)")
        bias -= 3

    # --- HARAMI (possível reversão / perda de força)
    # Bullish harami: candle 2 bearish longo, candle 3 pequeno dentro do corpo do 2
    bullish_harami = (m2["bearish"] and m2["long_body"] and m3["small_body"] and (min(o3, c3) >= min(o2, c2)) and (max(o3, c3) <= max(o2, c2)))
    if bullish_harami:
        patterns.append("Harami de Alta (perda de força da queda)")
        bias += 1

    # Bearish harami: candle 2 bullish longo, candle 3 pequeno dentro do corpo do 2
    bearish_harami = (m2["bullish"] and m2["long_body"] and m3["small_body"] and (min(o3, c3) >= min(o2, c2)) and (max(o3, c3) <= max(o2, c2)))
    if bearish_harami:
        patterns.append("Harami de Baixa (perda de força da alta)")
        bias -= 1

    return patterns, bias


def plot_candlestick_with_mas(hist: pd.DataFrame, symbol: str, name: str, trend: str) -> None:
    """Candlestick + MAs + volume (estilo próximo ao TradingView) usando mplfinance."""
    data = hist.copy()

    required_cols = {"Open", "High", "Low", "Close", "Volume"}
    if not required_cols.issubset(set(data.columns)):
        return

    style = mpf.make_mpf_style(
        base_mpf_style="yahoo",
        gridstyle="--",
        gridcolor="lightgray",
        rc={
            "axes.labelsize": 10,
            "axes.titlesize": 12,
            "figure.facecolor": "white",
        }
    )

    mpf.plot(
        data,
        type="candle",
        style=style,
        mav=(20, 50, 120),
        volume=True,
        title=f"{name} ({symbol}) – Tendência: {trend}",
        ylabel="Preço (R$)",
        ylabel_lower="Volume",
        figsize=(14, 8),
        tight_layout=True,
        show_nontrading=False
    )


def analyze_asset(symbol: str, config: dict) -> dict | None:
    t = yf.Ticker(symbol)
    hist = t.history(period=f"{LOOKBACK_DAYS}d", auto_adjust=False)

    if hist is None or hist.empty or len(hist) < 130:
        return None

    close = hist["Close"].astype(float)
    price = float(close.iloc[-1])

    ma20  = close.rolling(20).mean()
    ma50  = close.rolling(50).mean()
    ma120 = close.rolling(120).mean()

    ma20_last  = float(ma20.iloc[-1])
    ma50_last  = float(ma50.iloc[-1])
    ma120_last = float(ma120.iloc[-1])

    drop_vs_ma120 = (price / ma120_last) - 1 if ma120_last > 0 else 0.0
    dy = dividend_yield_ttm(t, price)

    # Tendência por MAs
    trend = classify_trend(ma20_last, ma50_last, ma120_last)

    # Força/momento (inclinação curta da MM20)
    ma20_slope = float(ma20.iloc[-1] - ma20.iloc[-5]) if len(ma20.dropna()) >= 6 else 0.0

    # Padrões técnicos já usados
    pullback = (trend == "ALTA") and (price < ma20_last) and (price > ma50_last * 0.97)
    esticado = price > ma20_last * 1.05
    queda_forte = (trend == "BAIXA")

    # Candlestick patterns
    candle_patterns, candle_bias = detect_candlestick_patterns(hist)

    # Sinais fundamentais/preço
    yield_signal = dy >= config["min_yield"]
    price_signal = drop_vs_ma120 <= config["max_drop"]

    # =========================
    # DECISÃO FINAL (híbrida + candles)
    # =========================
    # Regra-base:
    # - Compra forte: (DY ok OU desconto ok) + tendência de alta + não esticado
    # - Compra: (DY ok OU desconto ok) + não estar em tendência de baixa
    # - Evitar: tendência de baixa
    # - Aguardar: restante
    #
    # Ajuste por candles (objetivo):
    # - Se tendência NÃO é baixa e candle_bias >= +3: reforça compra (reversão/continuação bullish forte)
    # - Se esticado e candle_bias <= -2: evita compra (sinal bearish + esticado)
    # - Se tendência é baixa, candle bullish NÃO vira compra forte; no máximo "cautela/aguardar"
    zone = ""
    status = ""

    bullish_strong = candle_bias >= 3
    bearish_warn = candle_bias <= -2

    if (yield_signal or price_signal) and trend == "ALTA" and not esticado:
        zone = "🟢 COMPRA EM TENDÊNCIA DE ALTA"
        status = f"{Colors.GREEN}✅✅ COMPRAR FORTE{Colors.RESET}"

        if pullback:
            zone += " (Pullback)"

        # reforço por candle bullish forte
        if bullish_strong:
            zone += " + Candle bullish"
            status = f"{Colors.GREEN}✅✅ COMPRAR FORTE{Colors.RESET}"

    elif (yield_signal or price_signal) and trend != "BAIXA":
        zone = "🟡 COMPRA COM CAUTELA"
        status = f"{Colors.GREEN}✅ COMPRAR{Colors.RESET}"

        # se esticado, aguardar (mesmo se bom)
        if esticado:
            zone += " (Esticado)"
            status = f"{Colors.YELLOW}⏸️ AGUARDAR{Colors.RESET}"

        # se candle bearish em contexto frágil, aguardar
        if bearish_warn:
            zone += " (Candle bearish)"
            status = f"{Colors.YELLOW}⏸️ AGUARDAR{Colors.RESET}"

        # se candle bullish muito forte e NÃO esticado, pode manter compra
        if bullish_strong and not esticado:
            zone += " + Candle bullish"
            status = f"{Colors.GREEN}✅ COMPRAR{Colors.RESET}"

    elif queda_forte:
        zone = "🔴 TENDÊNCIA DE BAIXA"
        status = f"{Colors.RED}❌ EVITAR COMPRA{Colors.RESET}"
        # Mesmo com candle bullish, a regra é conservadora:
        if bullish_strong:
            zone += " (possível reversão, mas tendência ainda é baixa)"
            status = f"{Colors.YELLOW}⏸️ AGUARDAR{Colors.RESET}"

    else:
        zone = "⚪ NEUTRO / SEM PADRÃO CLARO"
        status = f"{Colors.YELLOW}⏸️ AGUARDAR{Colors.RESET}"

        # Em lateral, candle bullish forte pode permitir compra cautelosa
        if bullish_strong and (yield_signal or price_signal) and not esticado:
            zone = "🟡 LATERAL + Candle bullish"
            status = f"{Colors.GREEN}✅ COMPRAR{Colors.RESET}"

    return {
        "name": config["name"],
        "price": price,
        "dy": dy,
        "drop": drop_vs_ma120,
        "trend": trend,
        "ma20_slope": ma20_slope,
        "zone": zone,
        "status": status,
        "candle_patterns": candle_patterns,
        "candle_bias": candle_bias,
        "hist": hist
    }


# =========================
# EXECUÇÃO
# =========================
print("\n📊 RELATÓRIO DE OPORTUNIDADE – AÇÕES (DIVIDENDOS + TENDÊNCIA + CANDLESTICK)")
print("=" * 85)

for symbol, config in ASSETS.items():
    result = analyze_asset(symbol, config)

    if result is None:
        print(f"\n{symbol} – erro ao carregar dados ou histórico insuficiente.")
        continue

    print(f"\n🔹 {result['name']} ({symbol})")
    print(f"Preço atual: R$ {result['price']:.2f}")
    print(f"Dividend Yield (TTM): {result['dy']*100:.2f}%")
    print(f"Distância vs MM120: {result['drop']*100:.2f}%")
    print(f"Tendência (MAs): {Colors.CYAN}{result['trend']}{Colors.RESET}")
    print(f"Inclinação MM20 (5 dias): {result['ma20_slope']:.4f}")

    if SHOW_CANDLE_PATTERNS:
        if result["candle_patterns"]:
            print(f"Padrões de Candle: {', '.join(result['candle_patterns'])} (bias={result['candle_bias']:+d})")
        else:
            print("Padrões de Candle: nenhum relevante (bias=0)")

    print(f"Zona: {result['zone']}")
    print(f"👉 DECISÃO: {result['status']}")

    # Gráfico
    plot_candlestick_with_mas(
        result["hist"],
        symbol,
        result["name"],
        result["trend"]
    )

print("\nLegenda:")
print("✅✅ COMPRAR FORTE → sinal forte + tendência favorável (e/ou candle bullish reforçando)")
print("✅ COMPRAR       → sinal ok + sem tendência de baixa")
print("⏸️ AGUARDAR      → esticado, candle bearish, lateral sem convicção ou tendência de baixa")
print("❌ EVITAR COMPRA → tendência de baixa (regra conservadora)")
print("=" * 85)

print("\n⚠️ Aviso: isto é um modelo automatizado com critérios técnicos/fundamentais. "
      "Não é recomendação financeira profissional.")