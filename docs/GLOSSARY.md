# Sunburst Visualization Glossary

Shared terminology to ensure clear communication.

---

## Data Structure Terms

| Term | Definition | Example |
|------|------------|---------|
| **Root** | The center node of the sunburst | "Global Companies" |
| **Industry** | Top-level category (depth 1) | Technology, Finance, Automotive |
| **Subcategory** | Second-level grouping within an industry | "Technology Leaders", "information security" |
| **Entity** | A leaf node representing a single company | Google, Apple, IBM |

---

## Hierarchy Diagram

```
Root (Global Companies)
├── Industry (Technology)
│   ├── Subcategory (Technology Leaders)
│   │   ├── Entity (Google)
│   │   ├── Entity (Apple)
│   │   └── Entity (IBM)
│   └── Subcategory (information security)
│       ├── Entity (Lockheed Martin)
│       └── Entity (BAE Systems)
└── Industry (Finance)
    └── Subcategory (Finance Leaders)
        └── Entity (Goldman Sachs)
```

---

## UI Terms

| Term | Definition |
|------|------------|
| **Arc** | A curved segment in the sunburst chart |
| **Depth** | How many levels from the center (Root=0, Industry=1, Subcategory=2, Entity=3) |
| **Rank Window** | The currently visible slice of entities (e.g., ranks 1-10 of 100) |
| **Zoom** | Click to focus on a specific category, making it the new "center" |

---

## Data Properties

| Property | Meaning | Used For |
|----------|---------|----------|
| `name` | Display label | Arc label text |
| `value` | Sizing weight | Arc width (1 = equal, or log-scaled) |
| `real_value` | Raw popularity (sitelinks) | Tooltip display, sorting |
| `children` | Nested nodes | Hierarchy structure |

---

## Scroll Indicators

| State | Meaning |
|-------|---------|
| `📊 Showing all X entities` | All data fits in one view, no scroll needed |
| `📊 Ranks 1-10 of 50 (at start)` | Can scroll down for more |
| `📊 Ranks 41-50 of 50 (at end)` | Can scroll up for previous |
| `📊 Ranks 11-20 of 50 \| Shift+Scroll` | In the middle, can scroll both ways |
