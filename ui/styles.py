from __future__ import annotations

import streamlit as st

_CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Noto+Serif+SC:wght@500;700;800&family=Source+Serif+4:opsz,wght@8..60,600;8..60,700;8..60,800&display=swap');

:root {
  --bg: #f3efe7;
  --bg-quiet: #ebe3d6;
  --surface: #fffaf4;
  --surface-2: #f8f1e8;
  --surface-3: #e5dccf;
  --sidebar-bg: #d7d0c2;
  --sidebar-surface: #fbf5eb;
  --sidebar-surface-2: #efe6da;
  --text: #251e19;
  --muted: #62584f;
  --faint: #81756a;
  --line: rgba(37, 30, 25, 0.14);
  --line-strong: rgba(37, 30, 25, 0.26);
  --accent: #9a735f;
  --accent-2: #6a5146;
  --accent-soft: rgba(154, 115, 95, 0.14);
  --sage: #7d897c;
  --sage-soft: rgba(125, 137, 124, 0.15);
  --slate: #77838a;
  --clay: #b27c70;
  --clay-soft: rgba(178, 124, 112, 0.14);
  --sand: #b4a07b;
  --sand-soft: rgba(180, 160, 123, 0.16);
  --rose: #b88b82;
  --ink: #2c241f;
  --radius-sm: 5px;
  --radius: 7px;
  --radius-lg: 8px;
  --radius-control: 0.65rem;
  --reading-width: 52rem;
  --shadow-card:
    inset 0 1px 0 rgba(255, 252, 247, 0.72),
    0 1px 2px rgba(61, 45, 35, 0.06),
    0 12px 24px rgba(61, 45, 35, 0.08);
  --shadow-soft:
    inset 0 1px 0 rgba(255, 252, 247, 0.62),
    0 8px 18px rgba(61, 45, 35, 0.06);
  --shadow-pressed:
    inset 0 1px 3px rgba(61, 45, 35, 0.10),
    inset 0 -1px 0 rgba(255, 252, 247, 0.40);
  --ease: cubic-bezier(0.16, 1, 0.3, 1);
  --font-body: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei UI", "Segoe UI", system-ui, sans-serif;
  --font-brand: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", system-ui, sans-serif;
  --font-display: "Source Serif 4", Georgia, "Times New Roman", "Noto Serif SC", "Songti SC", serif;
  --font-ui: "PingFang SC", "Microsoft YaHei UI", "Segoe UI", system-ui, sans-serif;
  --font-mono: "SF Mono", "Cascadia Mono", ui-monospace, monospace;
}

html,
body,
[class*="css"] {
  font-family: var(--font-body);
}

.stApp,
[data-testid="stAppViewContainer"] {
  color: var(--text);
  background-color: var(--bg) !important;
  background-image:
    linear-gradient(180deg, rgba(255, 250, 244, 0.82), rgba(255, 250, 244, 0) 22rem),
    repeating-linear-gradient(0deg, rgba(37, 30, 25, 0.018) 0, rgba(37, 30, 25, 0.018) 1px, transparent 1px, transparent 6px) !important;
  font-variant-numeric: tabular-nums;
}

.block-container {
  max-width: 1320px;
  padding: 1.35rem 2.25rem 3.5rem;
}

[data-testid="stHeader"] {
  background: rgba(243, 239, 231, 0.94) !important;
  border-bottom: 1px solid var(--line);
}

[data-testid="stToolbar"],
[data-testid="stDecoration"],
[data-testid="stStatusWidget"],
[data-testid="stMainMenu"] button,
[data-testid="stToolbar"] button {
  color: var(--muted) !important;
}

h1,
h2,
h3,
h4,
h5,
h6 {
  color: var(--text);
  font-family: var(--font-ui);
  letter-spacing: 0;
}

p,
li,
small,
label,
span {
  color: inherit;
  font-family: var(--font-body);
  letter-spacing: 0;
}

a {
  color: var(--accent-2);
}

[data-testid="stMarkdownContainer"] a[href^="#"] {
  display: none !important;
}

hr,
[data-testid="stDivider"] {
  border-color: var(--line) !important;
}

.main-header {
  container-type: inline-size;
  overflow: hidden;
  padding-top: 0.32rem;
}

.hero-masthead {
  display: grid;
  grid-template-columns: minmax(0, 21rem) minmax(0, 1fr);
  min-height: 196px;
}

.hero-copy {
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: flex-start;
  padding: 1.1rem 0 1.25rem 0.2rem;
}

.hero-art {
  position: relative;
  min-width: 0;
  isolation: isolate;
  background: radial-gradient(ellipse at 42% 55%, var(--surface-2), transparent 66%);
}

.hero-art::before,
.hero-art::after {
  content: "";
  position: absolute;
  top: 50%;
  left: 43%;
  border-radius: 50%;
}

.hero-art::before {
  width: 19rem;
  max-width: 92%;
  height: 7.25rem;
  border: 1px solid var(--line);
  transform: translate(-50%, -50%) rotate(-24deg);
}

.hero-art::after {
  width: 0.42rem;
  height: 0.42rem;
  top: 22%;
  left: 63%;
  background: var(--sand);
  box-shadow: -9rem 5.2rem 0 -1px var(--clay);
  z-index: -1;
}

.hero-ring {
  position: absolute;
  width: 10.5rem;
  aspect-ratio: 1;
  top: 47%;
  left: 32%;
  transform: translate(-50%, -50%);
  border: 1.36rem solid transparent;
  border-radius: 50%;
  box-sizing: border-box;
  background:
    linear-gradient(var(--surface-2), var(--surface-2)) padding-box,
    conic-gradient(from 45deg, var(--clay), var(--sand), var(--sage), var(--slate), var(--rose), var(--clay)) border-box;
  opacity: 0.48;
}

.hero-companion {
  position: absolute;
  top: 50%;
  left: 47%;
  transform: translate(-50%, -50%);
  width: min(11.7rem, 100%);
  height: auto;
  aspect-ratio: 1;
  object-fit: contain;
}

.section-icon {
  width: 1.85rem;
  height: 1.85rem;
  display: inline-grid;
  place-items: center;
  flex: none;
  color: var(--accent-2);
  background: var(--accent-soft);
  border: 1px solid rgba(106, 81, 70, 0.14);
  border-radius: 999px;
}

.section-icon svg {
  width: 1rem;
  height: 1rem;
}

.hero-copy .hero-title {
  margin: 0 0 0.68rem;
  padding: 0;
  color: var(--text);
  font-family: var(--font-display);
  font-size: 3.35rem;
  font-weight: 800;
  line-height: 0.98;
  letter-spacing: -0.035em;
  white-space: nowrap;
}

.hero-desc {
  margin: 0;
  color: var(--muted);
  font-size: 0.98rem;
  line-height: 1.62;
}

.hero-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.55rem 1rem;
  margin-top: 1rem;
  color: var(--muted);
  font-size: 0.82rem;
}

.hero-meta time {
  font-weight: 600;
}

.hero-status {
  display: inline-flex;
  align-items: center;
  gap: 0.36rem;
  padding: 0.26rem 0.56rem;
  color: var(--text);
  font-family: var(--font-ui);
  font-size: 0.74rem;
  font-weight: 600;
  background: var(--surface-2);
  border: 1px solid var(--line);
  border-radius: 999px;
}

.hero-status-dot {
  width: 0.48rem;
  height: 0.48rem;
  border-radius: 50%;
  background: var(--sand);
}

.hero-status.is-online .hero-status-dot {
  background: var(--sage);
}

.hero-metrics {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin: 0;
  border-block: 1px solid var(--line);
}

.hero-metric {
  position: relative;
  min-width: 0;
  padding: 0.78rem 0.95rem;
}

.hero-metric + .hero-metric {
  border-left: 1px solid var(--line);
}

.hero-metric-reading {
  margin: 0;
}

.hero-mark {
  position: absolute;
  right: 0.86rem;
  top: 0.92rem;
  width: 0.9rem;
  height: 0.9rem;
}

.hero-mark--schedule {
  border: 1.5px solid var(--accent);
  border-radius: 3px;
  background: linear-gradient(var(--clay), var(--clay)) center 32% / 100% 1px no-repeat;
}

.hero-mark--tasks {
  background:
    linear-gradient(var(--sage), var(--sage)) left 12% / 100% 2px no-repeat,
    linear-gradient(var(--sage), var(--sage)) left 50% / 76% 2px no-repeat,
    linear-gradient(var(--sage), var(--sage)) left 88% / 54% 2px no-repeat;
}

.hero-mark--budget {
  border-radius: 50%;
  background: conic-gradient(var(--clay) var(--reading), var(--line) 0);
}

.hero-mark--budget::after {
  content: "";
  position: absolute;
  inset: 0.18rem;
  border-radius: inherit;
  background: var(--bg);
}

.hero-mark--water {
  border: 1.5px solid var(--slate);
  border-radius: 3px 3px 5px 5px;
  background: linear-gradient(to top, var(--slate) var(--reading), transparent 0);
}

.hero-metric-label,
.hero-metric-note {
  display: block;
  color: var(--muted);
  font-family: var(--font-ui);
  font-size: 0.78rem;
  line-height: 1.42;
}

.hero-metric-value {
  display: block;
  margin: 0.32rem 0 0.17rem;
  color: var(--text);
  font-family: var(--font-display);
  font-size: 1.64rem;
  font-weight: 800;
  line-height: 1;
  overflow-wrap: anywhere;
}

.hero-metric-label {
  padding-inline-end: 1.2rem;
  font-weight: 700;
}

.section-heading {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  margin: 0.75rem 0 0.3rem;
}

.section-heading::after {
  content: "";
  flex: 1;
  height: 1px;
  margin-left: 0.35rem;
  background: var(--line);
}

.section-heading .section-title {
  margin: 0;
  padding: 0;
  color: var(--text);
  font-family: var(--font-display);
  font-size: 1.38rem;
  font-weight: 800;
  line-height: 1.12;
  letter-spacing: 0;
}

.workspace-empty {
  display: flex;
  align-items: center;
  gap: 1rem;
  margin: 0;
  padding: 0.65rem 0.55rem;
  border-block: 1px dashed var(--line-strong);
}

.workspace-empty img {
  flex: none;
  width: 5.5rem;
  height: 5.5rem;
  object-fit: contain;
  background: radial-gradient(ellipse, var(--sand-soft), transparent 68%);
}

.workspace-empty figcaption {
  min-width: 0;
  overflow-wrap: anywhere;
}

.workspace-empty figcaption strong {
  display: block;
  margin-bottom: 0.34rem;
  font-size: 1.03rem;
}

.workspace-empty figcaption p {
  margin: 0;
  color: var(--muted);
  font-size: 0.88rem;
}

.alert-card {
  height: 116px;
  display: flex;
  flex-direction: column;
  gap: 0.34rem;
  padding: 0.64rem 1rem 0.82rem;
  color: var(--text);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: var(--shadow-card);
  transition: transform 180ms var(--ease), border-color 180ms var(--ease);
}

.alert-card:hover {
  transform: translateY(-1px);
  border-color: var(--line-strong);
}

.alert-card-head {
  height: 1.05rem;
  display: flex;
  align-items: center;
}

.alert-severity-badge {
  display: inline-flex;
  align-items: center;
  min-height: 1.14rem;
  padding: 0 0.36rem;
  color: var(--text);
  background: rgba(37, 30, 25, 0.08);
  border: 1px solid rgba(37, 30, 25, 0.10);
  border-radius: var(--radius-sm);
  font-size: 0.66rem;
  font-weight: 800;
  line-height: 1;
}

.alert-card-high .alert-severity-badge {
  color: #fffaf4;
  background: #bf675e;
  border-color: rgba(116, 55, 49, 0.18);
}

.alert-card-medium .alert-severity-badge {
  color: var(--text);
  background: #d9c69b;
  border-color: rgba(126, 97, 54, 0.18);
}

.alert-card-low .alert-severity-badge {
  color: var(--text);
  background: #cbd5c6;
  border-color: rgba(82, 99, 79, 0.18);
}

.alert-card-content {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 0.86rem;
  align-items: start;
  transform: translateY(-0.04rem);
}

.alert-card-high {
  background: #f6e8e3;
  border-color: rgba(178, 124, 112, 0.32);
}

.alert-card-medium {
  background: #f2eadc;
  border-color: rgba(180, 160, 123, 0.34);
}

.alert-card-low {
  background: #f6f3ec;
  border-color: rgba(125, 137, 124, 0.32);
}

.alert-card-icon {
  width: 2.1rem;
  height: 2.1rem;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--accent-soft);
  border: 1px solid rgba(106, 81, 70, 0.12);
  box-shadow: inset 0 1px 0 rgba(255, 252, 247, 0.70);
}

.alert-card-high .alert-card-icon {
  background: var(--clay-soft);
}

.alert-card-medium .alert-card-icon {
  background: var(--sand-soft);
}

.alert-card-low .alert-card-icon {
  background: var(--sage-soft);
}

.alert-card h4 {
  margin: 0 0 0.38rem;
  color: var(--text);
  font-family: var(--font-display);
  font-size: 1.03rem;
  font-weight: 700;
  line-height: 1.18;
  letter-spacing: 0;
}

.alert-card p {
  display: -webkit-box;
  -webkit-line-clamp: 1;
  -webkit-box-orient: vertical;
  overflow: hidden;
  margin: 0;
  color: var(--muted);
  font-size: 0.88rem;
  line-height: 1.45;
}

.alert-suggestion {
  min-height: 2.7rem;
  margin: 0.56rem 0 0.46rem;
  color: var(--faint);
  font-size: 0.82rem;
  line-height: 1.55;
}

.alert-suggestion.is-empty {
  opacity: 0;
}

.travel-item {
  position: relative;
  margin-bottom: 0.58rem;
  padding: 0.78rem 0.88rem;
  color: var(--text);
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  box-shadow: inset 0 1px 0 rgba(255, 252, 247, 0.64);
  clip-path: polygon(0 0, calc(100% - 0.72rem) 0, 100% 0.72rem, 100% 100%, 0 100%);
}

.travel-time {
  color: var(--accent-2);
  font-family: var(--font-mono);
  font-size: 0.76rem;
  font-weight: 700;
}

.travel-main {
  margin-top: 0.22rem;
  color: var(--text);
  font-family: var(--font-ui);
  font-weight: 700;
}

.travel-meta {
  margin-top: 0.24rem;
  color: var(--muted);
  font-size: 0.8rem;
}

[data-testid="stSidebar"] {
  background: var(--sidebar-bg) !important;
  background-image:
    linear-gradient(180deg, rgba(255, 250, 244, 0.24), rgba(255, 250, 244, 0)),
    repeating-linear-gradient(0deg, rgba(37, 30, 25, 0.025) 0, rgba(37, 30, 25, 0.025) 1px, transparent 1px, transparent 7px) !important;
  border-right: 1px solid rgba(37, 30, 25, 0.20);
  box-shadow: inset -1px 0 0 rgba(255, 250, 244, 0.52), 14px 0 34px rgba(61, 49, 41, 0.07);
}

[data-testid="stSidebar"] > div:first-child {
  padding: 1.2rem 0.85rem 1.8rem;
}

[data-testid="stSidebar"] .sidebar-brand {
  display: flex;
  align-items: center;
  gap: 0.72rem;
  margin: 0.15rem 0 0.9rem;
}

[data-testid="stSidebar"] .sidebar-brand-icon {
  width: 1.6rem;
  height: 1.6rem;
  display: inline-grid;
  place-items: center;
  color: var(--accent-2);
  background: rgba(255, 250, 244, 0.52);
  border: 1px solid rgba(37, 30, 25, 0.12);
  border-radius: 999px;
  box-shadow: inset 0 1px 0 rgba(255, 252, 247, 0.64);
}

[data-testid="stSidebar"] .sidebar-brand-icon svg {
  width: 0.95rem;
  height: 0.95rem;
}

[data-testid="stSidebar"] .sidebar-brand-title {
  color: var(--text);
  font-family: var(--font-brand);
  font-size: 1.24rem;
  font-weight: 800;
  line-height: 1.08;
  letter-spacing: 0;
}

[data-testid="stSidebar"] .sidebar-brand-subtitle {
  margin-top: 0.32rem;
  color: var(--faint);
  font-size: 0.78rem;
  line-height: 1.35;
}

[data-testid="stSidebar"] h2 {
  color: var(--text);
  font-family: var(--font-display);
  font-size: 1.4rem;
  font-weight: 800;
  line-height: 1.05;
  margin-bottom: 0.22rem;
  letter-spacing: 0;
}

[data-testid="stSidebar"] h3 {
  margin: 0.7rem 0 0.52rem;
  color: var(--text);
  font-family: var(--font-ui);
  font-size: 0.92rem;
  font-weight: 800;
  letter-spacing: 0;
}

[data-testid="stSidebar"] p,
[data-testid="stSidebar"] small,
[data-testid="stSidebar"] label,
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {
  color: var(--muted);
}

[data-testid="stSidebar"] strong {
  color: var(--text);
}

[data-testid="stSidebar"] hr {
  margin: 1.08rem 0;
  border-color: rgba(37, 30, 25, 0.15) !important;
  opacity: 1;
}

[data-testid="stSidebar"] [data-testid="stAlert"] {
  color: var(--text) !important;
  background: var(--sidebar-surface-2) !important;
  border: 1px solid rgba(106, 81, 70, 0.20) !important;
  border-radius: var(--radius) !important;
  box-shadow: var(--shadow-soft) !important;
}

[data-testid="stSidebar"] [data-testid="stAlert"] [class*="stAlertContainer"] {
  background: transparent !important;
  border: 0 !important;
}

[data-testid="stSidebar"] [data-testid="stAlert"] *,
[data-testid="stSidebar"] [data-testid="stAlert"] p,
[data-testid="stSidebar"] [data-testid="stAlert"] span,
[data-testid="stSidebar"] [data-testid="stAlert"] div {
  color: var(--text) !important;
}

[data-testid="stSidebar"] [data-testid="stMetric"] {
  padding: 0.58rem 0.28rem !important;
  background: transparent !important;
  border: 0 !important;
  border-bottom: 1px solid var(--line) !important;
  border-radius: 0 !important;
  box-shadow: none !important;
}

[data-testid="stSidebar"] [data-testid="stMetric"] * {
  min-width: 0 !important;
  overflow: visible !important;
  white-space: nowrap !important;
  text-overflow: clip !important;
}

[data-testid="stMetric"] {
  padding: 0.86rem 0.92rem !important;
  color: var(--text) !important;
  background: var(--surface) !important;
  border: 1px solid var(--line) !important;
  border-radius: var(--radius) !important;
  box-shadow: var(--shadow-card) !important;
  font-variant-numeric: tabular-nums;
}

:is(.st-key-ledger-readings, .st-key-training-readings) [data-testid="stHorizontalBlock"] {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 0;
  border-block: 1px solid var(--line);
}

:is(.st-key-ledger-readings, .st-key-training-readings) [data-testid="stColumn"] {
  width: auto !important;
  min-width: 0 !important;
}

:is(.st-key-ledger-readings, .st-key-training-readings) [data-testid="stColumn"] + [data-testid="stColumn"] {
  border-left: 1px solid var(--line);
}

:is(.st-key-ledger-readings, .st-key-training-readings) [data-testid="stMetric"] {
  padding: 0.65rem 0.78rem !important;
  background: transparent !important;
  border: 0 !important;
  border-radius: 0 !important;
  box-shadow: none !important;
}

[data-testid="stMetricLabel"] p {
  color: var(--muted) !important;
  font-family: var(--font-ui) !important;
  font-size: 0.78rem !important;
  font-weight: 700 !important;
  letter-spacing: 0 !important;
}

[data-testid="stMetricValue"],
[data-testid="stMetricValue"] p {
  color: var(--text) !important;
  font-family: var(--font-display) !important;
  font-size: 1.72rem !important;
  font-weight: 800 !important;
  line-height: 1.12 !important;
  letter-spacing: 0 !important;
}

[data-testid="stSidebar"] [data-testid="stMetricValue"],
[data-testid="stSidebar"] [data-testid="stMetricValue"] p {
  font-size: 1.34rem !important;
}

[data-testid="stMetricDelta"],
[data-testid="stMetricDelta"] p {
  color: var(--faint) !important;
  font-size: 0.68rem !important;
  line-height: 1.25 !important;
}

[data-testid="stExpander"] {
  border-bottom: 1px solid var(--line);
}

[data-testid="stExpander"] details {
  background: transparent;
  border: 0;
}

[data-testid="stExpander"] summary {
  min-height: 2.7rem;
  padding-inline: 0.5rem;
  background: transparent;
  border-radius: var(--radius-control);
  color: var(--text);
  font-family: var(--font-ui);
  font-weight: 700;
}

[data-testid="stExpander"] summary:hover {
  background: var(--accent-soft);
}

[data-testid="stExpander"] [data-testid="stForm"] {
  padding: 0;
  border: 0;
}

:is(.stButton, [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"], [data-testid="stLinkButton"]) > :is(button, a) {
  display: inline-flex;
  justify-content: center;
  align-items: center;
  min-height: 2.75rem;
  padding: 0.42rem 0.9rem;
  text-align: center;
  line-height: 1.4;
  color: var(--text);
  background: var(--surface);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-control);
  font-family: var(--font-ui);
  font-weight: 700;
}

:is(.stButton, [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"], [data-testid="stLinkButton"]) > :is(button, a):hover:not(:disabled, [aria-disabled="true"]) {
  color: var(--text);
  background: var(--surface-2);
  border-color: rgba(106, 81, 70, 0.42);
}

:is(.stButton, [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"], [data-testid="stLinkButton"]) > :is([data-testid^="stBaseButton-primary"], [data-testid^="stBaseLinkButton-primary"]) {
  color: var(--surface);
  background: var(--accent-2);
  border-color: var(--accent-2);
}

:is(.stButton, [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"], [data-testid="stLinkButton"]) > :is([data-testid^="stBaseButton-primary"], [data-testid^="stBaseLinkButton-primary"]):hover:not(:disabled, [aria-disabled="true"]) {
  color: var(--surface);
  background: var(--ink);
  border-color: var(--ink);
}

:is(.stButton, [data-testid="stFormSubmitButton"]) > button[data-testid^="stBaseButton-tertiary"] {
  color: var(--accent-2);
  background: transparent;
  border-color: transparent;
}

:is(.stButton, [data-testid="stFormSubmitButton"], [data-testid="stDownloadButton"], [data-testid="stLinkButton"]) > :is(button, a):is(:disabled, [aria-disabled="true"]) {
  color: var(--muted);
  background: var(--surface-3);
  border-color: var(--line);
}

:is(button, summary, a):focus-visible {
  outline: 2px solid var(--accent-2);
  outline-offset: -2px;
}

:is(textarea, input):focus-visible {
  border-color: var(--accent) !important;
  box-shadow: 0 0 0 2px var(--accent-soft) !important;
}

:is(.st-key-model-settings, .st-key-chat-content) {
  max-width: var(--reading-width);
  margin-inline: auto;
}

.st-key-model-settings [data-testid="stExpander"] {
  border-top: 1px solid var(--line);
}

.st-key-model-settings [data-testid="stCaptionContainer"] p,
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
  color: var(--muted) !important;
}

:is(.st-key-model-settings, [data-testid="stSidebar"]) [data-testid="stCaptionContainer"] {
  opacity: 1;
}

.st-key-model-settings :is([data-baseweb="input"], [data-baseweb="select"] > div) {
  border-radius: var(--radius-control) !important;
}

.st-key-model-target [role="radiogroup"] {
  gap: 0.35rem;
}

.st-key-model-target [role="radio"] {
  min-height: 2.65rem;
  margin: 0;
  border: 1px solid transparent;
  border-radius: 999px;
  color: var(--muted);
  background: transparent;
}

.st-key-model-target [role="radio"][aria-checked="true"] {
  color: var(--accent-2);
  background: var(--accent-soft);
  border-color: var(--line-strong);
}

.st-key-model-actions {
  margin-top: 0.25rem;
}

.st-key-sidebar-quick-actions :is(button, [role="combobox"]) {
  min-height: 2.75rem;
}

[data-testid="stTabs"] [role="tablist"] {
  gap: 0.62rem;
  width: fit-content;
  max-width: 100%;
  padding: 0;
  margin: 0.65rem 0 0.65rem;
  background: transparent;
  border-bottom: 1px solid var(--line);
}

[data-testid="stTabs"] button[data-baseweb="tab"],
[data-testid="stTabs"] [role="tab"] {
  min-height: 2.75rem;
  padding: 0.45rem 0.65rem 0.52rem;
  color: var(--muted);
  background: transparent !important;
  border: 0 !important;
  border-bottom: 2px solid transparent !important;
  border-radius: 0 !important;
  box-shadow: none !important;
  font-family: var(--font-ui);
  font-weight: 700;
  transition: color 160ms var(--ease), border-color 160ms var(--ease);
}

[data-testid="stTabs"] button[data-baseweb="tab"] *,
[data-testid="stTabs"] [role="tab"] * {
  background: transparent !important;
  box-shadow: none !important;
}

[data-testid="stTabs"] button[data-baseweb="tab"]:hover,
[data-testid="stTabs"] [role="tab"]:hover {
  color: var(--text);
}

[data-testid="stTabs"] button[aria-selected="true"],
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
  color: var(--text) !important;
  border-bottom-color: var(--accent) !important;
}

[data-testid="stTabs"] button[aria-selected="true"] *,
[data-testid="stTabs"] [role="tab"][aria-selected="true"] * {
  color: var(--text) !important;
}

[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
  display: none;
}

.st-key-agent_workspace_mode [role="radiogroup"] button {
  min-height: 2.75rem;
  margin: 0;
  padding: 0.42rem 0.79rem;
  border: 1px solid transparent;
  border-radius: 999px;
  background: transparent;
  color: var(--muted);
  font-family: var(--font-ui);
}

.st-key-agent_workspace_mode [role="radiogroup"] {
  flex-wrap: wrap;
  gap: 0.25rem 0.32rem;
}

.st-key-agent_workspace_mode [role="radiogroup"] button:hover:not(:disabled) {
  background: var(--surface-2);
  color: var(--text);
}

.st-key-agent_workspace_mode [role="radiogroup"] button[aria-checked="true"] {
  color: var(--accent-2);
  background: var(--accent-soft);
  border-color: var(--line-strong);
  font-weight: 700;
}

[data-testid="stTabs"] [role="tab"]:focus-visible,
.st-key-agent_workspace_mode button:focus-visible {
  outline: 2px solid var(--accent-2);
  outline-offset: -3px;
}

[data-testid="stChatMessage"] {
  align-items: flex-start;
  background: transparent;
  border-bottom: 1px solid var(--line);
  border-radius: 0;
  padding: 0.9rem 0.35rem;
}

[data-testid="stChatMessage"] > :not([data-testid="stChatMessageContent"]) {
  border-radius: 50%;
}

[data-testid="stChatMessageContent"] {
  min-width: 0;
  overflow-wrap: anywhere;
}

[data-testid="stChatMessage"] code,
[data-testid="stChatMessage"] pre,
[data-testid="stChatMessage"] pre code {
  background: rgba(37, 30, 25, 0.06) !important;
  border-radius: var(--radius-sm) !important;
  font-family: var(--font-mono) !important;
}

[data-testid="stChatMessageContent"] p {
  color: var(--text);
  line-height: 1.72;
}

[data-testid="stChatMessageContent"] li + li {
  margin-top: 0.24rem;
}

[data-testid="stChatInput"] textarea {
  min-height: 3rem !important;
  padding: 0.75rem;
  line-height: 1.375rem;
  color: var(--text) !important;
  background: var(--surface) !important;
  border: 1px solid var(--line-strong) !important;
  border-radius: var(--radius-control) !important;
  font-family: var(--font-body) !important;
}

[data-testid="stChatInput"] textarea::placeholder {
  color: var(--faint) !important;
}

[data-testid="stDataFrame"],
[data-testid="stTable"] {
  overflow: hidden;
  background: rgba(255, 250, 244, 0.88) !important;
  border: 1px solid var(--line) !important;
  border-radius: var(--radius) !important;
  box-shadow: var(--shadow-card) !important;
}

[data-testid="stPlotlyChart"] {
  background: transparent !important;
}

[data-testid="stDataFrame"] * {
  color: var(--text);
  font-family: var(--font-ui);
}

[data-testid="stPlotlyChart"] {
  padding: 0.35rem;
}

[data-testid="stAlert"] {
  color: var(--text) !important;
  background: var(--surface-2) !important;
  border: 1px solid var(--line) !important;
  border-radius: var(--radius) !important;
}

[data-testid="stProgress"] [data-testid="stMarkdownContainer"] p {
  color: var(--muted);
  font-weight: 600;
}

[data-testid="stProgressBarTrack"] {
  background: var(--surface-3) !important;
  border-radius: 999px;
}

[data-testid="stProgressBarTrack"] > div {
  background: var(--accent) !important;
  border-radius: 999px;
}

.sidebar-progress-note {
  margin: 0.24rem 0 0.72rem;
  color: var(--muted);
  font-family: var(--font-ui);
  font-size: 0.78rem;
  font-weight: 700;
  line-height: 1.25;
}

[data-testid="stCheckbox"] label,
[data-testid="stSelectbox"] label,
[data-testid="stNumberInput"] label,
[data-testid="stTextInput"] label,
[data-testid="stFileUploader"] label {
  color: var(--muted) !important;
  font-family: var(--font-ui) !important;
  font-weight: 700;
}

[data-baseweb="input"],
[data-baseweb="select"] > div,
textarea {
  color: var(--text) !important;
  background: var(--surface) !important;
  border-color: var(--line-strong) !important;
  border-radius: var(--radius-sm) !important;
  font-family: var(--font-body) !important;
}

[data-baseweb="popover"],
[data-baseweb="menu"] {
  color: var(--text) !important;
  background: var(--surface) !important;
}

[role="option"] {
  color: var(--text) !important;
  font-family: var(--font-ui) !important;
}

[data-testid="stCaptionContainer"],
[data-testid="stCaptionContainer"] * {
  color: var(--faint) !important;
  font-family: var(--font-ui) !important;
}

code,
pre {
  color: var(--text) !important;
  background: #efe5d8 !important;
  border-radius: var(--radius-sm) !important;
  font-family: var(--font-mono) !important;
}

h4 {
  margin: 1rem 0 0.58rem;
  color: var(--text);
  font-family: var(--font-display);
  font-size: 1.45rem;
  font-weight: 800;
  line-height: 1.16;
  letter-spacing: 0;
}

@container (max-width: 680px) {
  .hero-masthead {
    grid-template-columns: minmax(0, 1.04fr) minmax(0, 0.96fr);
    min-height: 182px;
  }

  .hero-copy {
    padding: 0.95rem 0 1rem 0.45rem;
  }

  .hero-copy .hero-title {
    font-size: 2.65rem;
  }

  .hero-ring {
    width: 9.1rem;
    border-width: 1.1rem;
    left: 40%;
  }

  .hero-companion {
    width: min(11.5rem, 100%);
    left: 53%;
  }

  .hero-metrics {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .hero-metric:nth-child(3) {
    border-left: 0;
  }

  .hero-metric:nth-child(n + 3) {
    border-top: 1px solid var(--line);
  }
}

@container (max-width: 420px) {
  .hero-masthead {
    grid-template-columns: minmax(0, 1.18fr) minmax(0, 0.82fr);
    min-height: 164px;
  }

  .hero-copy {
    padding: 0.75rem 0 0.8rem 0.3rem;
  }

  .hero-copy .hero-title {
    font-size: 2.12rem;
  }

  .hero-desc {
    font-size: 0.82rem;
  }

  .hero-meta {
    gap: 0.38rem 0.52rem;
    margin-top: 0.65rem;
    font-size: 0.72rem;
  }

  .hero-art::before {
    height: 4.6rem;
  }

  .hero-art::after {
    box-shadow: none;
  }

  .hero-ring {
    width: min(6.75rem, 89%);
    border-width: 0.82rem;
  }

  .hero-companion {
    width: min(8.55rem, 107%);
    left: 54%;
  }

  .hero-metric {
    padding: 0.64rem 0.8rem;
  }

  .hero-mark {
    right: 0.65rem;
    top: 0.71rem;
  }

  .hero-metric-value {
    font-size: 1.48rem;
  }
}

@container (max-width: 350px) {
  .hero-copy .hero-title {
    font-size: 1.76rem;
  }
}

@media (max-width: 900px) {
  .block-container {
    padding: 1rem 1rem 2.4rem;
  }

  .alert-card {
    height: auto;
    min-height: 132px;
  }

  :is(.st-key-ledger-readings, .st-key-training-readings) [data-testid="stHorizontalBlock"] {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  :is(.st-key-ledger-readings, .st-key-training-readings) [data-testid="stColumn"]:nth-child(3) {
    border-left: 0;
  }

  :is(.st-key-ledger-readings, .st-key-training-readings) [data-testid="stColumn"]:nth-child(n + 3) {
    border-top: 1px solid var(--line);
  }
}

@media (max-width: 500px) {
  .st-key-model-settings [data-testid="stForm"] [data-testid="stColumn"] {
    flex: 1 1 100%;
    width: 100% !important;
  }

  [data-testid="stTabs"] [role="tablist"] {
    gap: 0.2rem;
  }

  [data-testid="stTabs"] [role="tab"] {
    padding-inline: 0.42rem;
  }
}

@media (max-width: 360px) {
  [data-testid="stTabs"] [role="tablist"] {
    gap: 0.1rem;
    width: 100%;
  }

  [data-testid="stTabs"] [role="tab"] {
    flex: 1 1 0;
    min-width: 0 !important;
    padding-inline: 0.2rem;
  }

  [data-testid="stTabs"] [role="tab"] p {
    font-size: 0.82rem;
    white-space: normal;
  }

  .workspace-empty img {
    width: 4.5rem;
    height: 4.5rem;
  }
}

@media (prefers-reduced-motion: reduce) {
  [data-testid="stTabs"] [role="tab"],
  .st-key-agent_workspace_mode button {
    transition: none;
  }
}
</style>"""

_PWA_META = """
<link rel="manifest" href="/app/static/manifest.json">
<meta name="theme-color" content="#f3efe7">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<link rel="apple-touch-icon" href="/app/static/icon.svg">
<script>
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/app/static/sw.js')
        .then(function(reg) { console.log('SW registered:', reg.scope); })
        .catch(function(err) { console.log('SW registration failed:', err); });
}
</script>
"""


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def inject_pwa_meta() -> None:
    st.markdown(_PWA_META, unsafe_allow_html=True)
