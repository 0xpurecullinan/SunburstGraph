# Sunburst Visualization Glossary

Shared terminology to ensure clear communication.

---

## Data Structure Terms

| Term | Definition | Example |
|------|------------|---------|
| **Root** | The center node of the sunburst | "Wikipedia Knowledge" |
| **Industry** | Top-level category (depth 1) | Technology, History, Culture |
| **Subcategory** | Second-level grouping | "Top Technology Concepts", "Nanotechnology" |
| **Entity** | A leaf node representing a concept or item | AI, World War II, Einstein |

---

## Hierarchy Diagram

```
Root (Wikipedia Knowledge)
├── Category (Technology)
│   ├── Subcategory (Top Technology Concepts)
│   │   ├── Entity (Internet)
│   │   ├── Entity (Computer)
│   │   └── Entity (Artificial Intelligence)
│   └── Subcategory (Nanotechnology)
│       ├── Entity (Graphene)
│       └── Entity (Carbon nanotube)
└── Category (History)
    └── Subcategory (Top History Concepts)
        └── Entity (World War II)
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
