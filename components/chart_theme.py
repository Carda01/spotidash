import plotly.graph_objects as go


# Match the content and accent colors in assets/dashboard.css.
CHART_INK = "#162937"
CHART_ACCENT = "#22d563"
CHART_ACCENT_LINE = "#148441"
CHART_GRID = "#dce7eb"
CHART_TEMPLATE = go.layout.Template(
    layout=dict(
        font=dict(
            family="Plus Jakarta Sans, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
            color="#425865",
            size=12,
        ),
        paper_bgcolor="rgba(0, 0, 0, 0)",
        plot_bgcolor="rgba(0, 0, 0, 0)",
        hoverlabel=dict(bgcolor=CHART_INK, bordercolor=CHART_INK, font_color="#ffffff", align="left"),
        xaxis=dict(gridcolor=CHART_GRID, zerolinecolor=CHART_GRID),
        yaxis=dict(gridcolor=CHART_GRID, zerolinecolor=CHART_GRID),
    )
)
