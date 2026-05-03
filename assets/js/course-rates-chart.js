(() => {
  const REFRESH_MS = 15000;
  const CACHE_TTL_MS = 120000;
  const CANDLE_COUNTS = { "1D": 72, "1W": 84, "1M": 90, "1Y": 60 };

  const PAIRS = {
    USDT_RUB: { label: "USDT/RUB", coinId: "tether", vsCurrency: "rub", priceDecimals: 4 },
    BTC_USDT: { label: "BTC/USDT", coinId: "bitcoin", vsCurrency: "usd", priceDecimals: 2 },
    ETH_USDT: { label: "ETH/USDT", coinId: "ethereum", vsCurrency: "usd", priceDecimals: 2 },
  };

  const RANGES = {
    "1D": { days: 1 },
    "1W": { days: 7 },
    "1M": { days: 30 },
    "1Y": { days: 365 },
  };

  const dom = {
    pairSwitcher: document.getElementById("pair-switcher"),
    rangeSwitcher: document.getElementById("range-switcher"),
    currentPrice: document.getElementById("current-price"),
    priceChange: document.getElementById("price-change"),
    priceChangeIcon: document.getElementById("price-change-icon"),
    priceChangeValue: document.getElementById("price-change-value"),
    volumeValue: document.getElementById("volume-value"),
    chartLabel: document.getElementById("chart-label"),
    chartContainer: document.getElementById("rate-chart"),
    emptyState: document.getElementById("chart-empty-state"),
    pairRateLabels: document.querySelectorAll("[data-pair-rate]"),
  };

  let selectedPair = "USDT_RUB";
  let selectedRange = "1D";
  let refreshTimer = null;
  let isLoading = false;
  let fitContentOnNextRender = true;
  let pairRatesCache = { data: null, timestamp: 0 };
  const chartDataCache = new Map();
  let isClampingRange = false;
  let lastCandleCount = 0;

  if (!window.LightweightCharts || !dom.chartContainer) {
    console.error("Lightweight Charts is not available.");
    return;
  }

  const lw = window.LightweightCharts;
  const crosshairMode = (lw.CrosshairMode && lw.CrosshairMode.Normal) || 0;
  const chart = window.LightweightCharts.createChart(dom.chartContainer, {
    width: dom.chartContainer.clientWidth,
    height: dom.chartContainer.clientHeight,
    layout: {
      background: { color: "#ffffff00" },
      textColor: "#64748b",
      fontFamily: "Manrope, sans-serif",
    },
    grid: {
      vertLines: { color: "rgba(100,116,139,0.12)" },
      horzLines: { color: "rgba(100,116,139,0.16)" },
    },
    rightPriceScale: {
      borderVisible: false,
      scaleMargins: { top: 0.12, bottom: 0.2 },
    },
    timeScale: {
      borderVisible: false,
      timeVisible: true,
      secondsVisible: false,
      fixLeftEdge: true,
      fixRightEdge: true,
      rightOffset: 0,
    },
    crosshair: {
      mode: crosshairMode,
      vertLine: { width: 1, color: "rgba(15,23,42,0.45)", style: 2 },
      horzLine: { width: 1, color: "rgba(15,23,42,0.45)", style: 2 },
    },
  });

  const candleSeriesOptions = {
    upColor: "rgba(28,96,163,0.45)",
    downColor: "rgba(220,38,38,0.45)",
    borderUpColor: "#1c60a3",
    borderDownColor: "#dc2626",
    wickUpColor: "#1c60a3",
    wickDownColor: "#dc2626",
    priceLineVisible: false,
    lastValueVisible: true,
  };
  const volumeSeriesOptions = {
    priceFormat: { type: "volume" },
    priceScaleId: "",
    lastValueVisible: false,
    priceLineVisible: false,
  };

  const candleSeries =
    typeof chart.addCandlestickSeries === "function"
      ? chart.addCandlestickSeries(candleSeriesOptions)
      : chart.addSeries(lw.CandlestickSeries, candleSeriesOptions);

  const volumeSeries =
    typeof chart.addHistogramSeries === "function"
      ? chart.addHistogramSeries(volumeSeriesOptions)
      : chart.addSeries(lw.HistogramSeries, volumeSeriesOptions);
  if (volumeSeries?.priceScale) {
    volumeSeries.priceScale().applyOptions({ scaleMargins: { top: 0.8, bottom: 0 } });
  }

  const clampVisibleRange = (range) => {
    if (!range || isClampingRange || lastCandleCount <= 0) return;

    const minFrom = -0.5;
    const maxTo = lastCandleCount - 0.5;
    const fullLength = maxTo - minFrom;
    const rangeLength = range.to - range.from;
    const epsilon = 1e-3;

    let from = range.from;
    let to = range.to;

    // Keep stable behavior when viewport is wider than dataset.
    if (rangeLength >= fullLength) {
      from = minFrom;
      to = maxTo;
    } else {
      if (from < minFrom) {
        from = minFrom;
        to = from + rangeLength;
      }
      if (to > maxTo) {
        to = maxTo;
        from = to - rangeLength;
      }
    }

    if (from < minFrom) {
      from = minFrom;
    }
    if (to > maxTo) {
      to = maxTo;
    }

    if (Math.abs(from - range.from) > epsilon || Math.abs(to - range.to) > epsilon) {
      isClampingRange = true;
      chart.timeScale().setVisibleLogicalRange({ from, to });
      isClampingRange = false;
    }
  };

  if (typeof chart.timeScale().subscribeVisibleLogicalRangeChange === "function") {
    chart.timeScale().subscribeVisibleLogicalRangeChange(clampVisibleRange);
  }

  const resizeChart = () => {
    chart.applyOptions({
      width: dom.chartContainer.clientWidth,
      height: dom.chartContainer.clientHeight,
    });
  };
  const resizeObserver = new ResizeObserver(resizeChart);
  resizeObserver.observe(dom.chartContainer);

  const setActiveButton = (container, keyName, value) => {
    const buttons = container ? Array.from(container.querySelectorAll("button")) : [];
    for (const button of buttons) {
      const isActive = button.dataset[keyName] === value;
      button.classList.toggle("neumorphic-raised", isActive);
      button.classList.toggle("bg-surface", isActive);
      button.classList.toggle("text-primary", isActive);
      button.classList.toggle("text-outline", !isActive);
      button.classList.toggle("border-primary/10", isActive);
      button.classList.toggle("border-transparent", !isActive);
    }
  };

  const formatPrice = (value, decimals) =>
    new Intl.NumberFormat("ru-RU", {
      minimumFractionDigits: 0,
      maximumFractionDigits: decimals,
    }).format(value);

  const formatCompact = (value) =>
    new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 2 }).format(value);

  const applyChangeStyle = (changePercent) => {
    const up = changePercent >= 0;
    dom.priceChange.classList.toggle("text-error", !up);
    dom.priceChange.classList.toggle("text-primary", up);
    dom.priceChangeIcon.textContent = up ? "trending_up" : "trending_down";
  };

  const buildCandles = (prices, volumes, rangeKey) => {
    const targetCount = CANDLE_COUNTS[rangeKey] || 60;
    const bucketSize = Math.max(1, Math.ceil(prices.length / targetCount));
    const candles = [];

    for (let i = 0; i < prices.length; i += bucketSize) {
      const priceBucket = prices.slice(i, i + bucketSize);
      if (!priceBucket.length) continue;
      const volumeBucket = volumes.slice(i, i + bucketSize);
      const values = priceBucket.map((item) => item[1]);
      const lastVolume = volumeBucket.length ? volumeBucket[volumeBucket.length - 1][1] : 0;

      candles.push({
        time: Math.floor(priceBucket[priceBucket.length - 1][0] / 1000),
        open: priceBucket[0][1],
        high: Math.max(...values),
        low: Math.min(...values),
        close: priceBucket[priceBucket.length - 1][1],
        volume: lastVolume,
      });
    }

    return candles.slice(-targetCount);
  };

  const buildUrl = (pairConfig, rangeConfig) => {
    const params = new URLSearchParams({
      vs_currency: pairConfig.vsCurrency,
      days: String(rangeConfig.days),
    });
    if (rangeConfig.days > 90) params.set("interval", "daily");
    return `https://api.coingecko.com/api/v3/coins/${pairConfig.coinId}/market_chart?${params.toString()}`;
  };

  const getCacheKey = () => `${selectedPair}:${selectedRange}`;

  const updatePairRateCards = async ({ force = false } = {}) => {
    const cacheFresh = Date.now() - pairRatesCache.timestamp < CACHE_TTL_MS;
    if (!force && cacheFresh && pairRatesCache.data) {
      for (const node of dom.pairRateLabels) {
        const pairValue = pairRatesCache.data[node.dataset.pairRate];
        if (!pairValue) continue;
        node.textContent = formatPrice(pairValue.value, pairValue.decimals);
      }
      return;
    }

    const url =
      "https://api.coingecko.com/api/v3/simple/price?ids=tether,bitcoin,ethereum&vs_currencies=usd,rub";
    const response = await fetch(url, { headers: { accept: "application/json" } });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const data = await response.json();

    const rates = {
      USDT_RUB: { value: Number(data?.tether?.rub || 0), decimals: PAIRS.USDT_RUB.priceDecimals },
      BTC_USDT: { value: Number(data?.bitcoin?.usd || 0), decimals: PAIRS.BTC_USDT.priceDecimals },
      ETH_USDT: { value: Number(data?.ethereum?.usd || 0), decimals: PAIRS.ETH_USDT.priceDecimals },
    };
    pairRatesCache = { data: rates, timestamp: Date.now() };

    for (const node of dom.pairRateLabels) {
      const pairValue = rates[node.dataset.pairRate];
      if (!pairValue) continue;
      node.textContent = formatPrice(pairValue.value, pairValue.decimals);
    }
  };

  const clearChart = () => {
    candleSeries.setData([]);
    volumeSeries.setData([]);
  };

  const applyPayload = (payload, pair) => {
    const prices = Array.isArray(payload.prices) ? payload.prices : [];
    const volumes = Array.isArray(payload.total_volumes) ? payload.total_volumes : [];
    if (prices.length < 2) throw new Error("Not enough points");

    const firstPrice = prices[0][1];
    const lastPrice = prices[prices.length - 1][1];
    const changePercent = ((lastPrice - firstPrice) / firstPrice) * 100;
    const lastVolume = volumes.length ? volumes[volumes.length - 1][1] : 0;

    const candles = buildCandles(prices, volumes, selectedRange);
    if (!candles.length) throw new Error("No candles");
    lastCandleCount = candles.length;

    candleSeries.setData(candles.map(({ time, open, high, low, close }) => ({ time, open, high, low, close })));
    volumeSeries.setData(
      candles.map(({ time, open, close, volume }) => ({
        time,
        value: volume,
        color: close >= open ? "rgba(28,96,163,0.25)" : "rgba(220,38,38,0.25)",
      }))
    );
    if (fitContentOnNextRender) {
      chart.timeScale().fitContent();
      fitContentOnNextRender = false;
    }

    dom.emptyState.classList.add("hidden");
    dom.currentPrice.textContent = formatPrice(lastPrice, pair.priceDecimals);
    dom.priceChangeValue.textContent = ` ${changePercent >= 0 ? "+" : ""}${changePercent.toFixed(2)}%`;
    dom.volumeValue.textContent = `$${formatCompact(lastVolume)}`;
    applyChangeStyle(changePercent);
  };

  const loadChart = async ({ force = false } = {}) => {
    if (isLoading) return;
    isLoading = true;
    const pair = PAIRS[selectedPair];
    const range = RANGES[selectedRange];
    dom.chartLabel.textContent = `${pair.label} · ${selectedRange}`;

    try {
      const cacheKey = getCacheKey();
      const cached = chartDataCache.get(cacheKey);
      const cacheIsFresh = cached && Date.now() - cached.timestamp < CACHE_TTL_MS;

      if (!force && cacheIsFresh) {
        applyPayload(cached.payload, pair);
      } else {
        const response = await fetch(buildUrl(pair, range), { headers: { accept: "application/json" } });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const payload = await response.json();
        chartDataCache.set(cacheKey, { payload, timestamp: Date.now() });
        applyPayload(payload, pair);
      }

      try {
        await updatePairRateCards({ force: false });
      } catch (rateError) {
        console.error("Failed to load pair rates:", rateError);
      }
    } catch (error) {
      clearChart();
      dom.currentPrice.textContent = "--";
      dom.priceChangeValue.textContent = " --";
      dom.volumeValue.textContent = "--";
      dom.emptyState.classList.remove("hidden");
      console.error("Failed to load chart data:", error);
    } finally {
      isLoading = false;
    }
  };

  const startAutoRefresh = () => {
    if (refreshTimer) clearInterval(refreshTimer);
    refreshTimer = setInterval(() => {
      loadChart({ force: true });
    }, REFRESH_MS);
  };

  dom.pairSwitcher?.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-pair]");
    if (!button) return;
    selectedPair = button.dataset.pair;
    fitContentOnNextRender = true;
    setActiveButton(dom.pairSwitcher, "pair", selectedPair);
    loadChart();
  });

  dom.rangeSwitcher?.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-range]");
    if (!button) return;
    selectedRange = button.dataset.range;
    fitContentOnNextRender = true;
    setActiveButton(dom.rangeSwitcher, "range", selectedRange);
    loadChart();
  });

  setActiveButton(dom.pairSwitcher, "pair", selectedPair);
  setActiveButton(dom.rangeSwitcher, "range", selectedRange);
  loadChart({ force: true });
  startAutoRefresh();
})();
