# Sunburst.js Deep Dive

Complete technical documentation of the frontend visualization engine.

---

## File Overview

| Property | Value |
|----------|-------|
| **Location** | `frontend/sunburst.js` |
| **Lines** | 344 |
| **Dependencies** | D3.js v7 |
| **Pattern** | IIFE (Immediately Invoked Function Expression) |

---

## Architecture Diagram

```mermaid
graph TD
    A[DOMContentLoaded] --> B[loadData]
    B --> C[fetch sunburst_data.json]
    C --> D[countMaxEntities]
    D --> E[filterByRank]
    E --> F[buildChart]
    
    F --> G[d3.hierarchy]
    G --> H[d3.partition]
    H --> I[Create SVG]
    I --> J[Render Arcs]
    I --> K[Render Labels]
    I --> L[Setup Event Handlers]
    
    L --> M[click → zoom]
    L --> N[wheel → scroll ranks]
    L --> O[keyboard → navigate]
    
    style B fill:#e3f2fd
    style F fill:#fff3e0
    style L fill:#e8f5e9
```

---

## Configuration (Lines 14-18)

```javascript
const CONFIG = {
    dataUrl: '../backend/sunburst_data.json',  // Data source
    width: 928,                                 // SVG width in pixels
    rankWindowSize: 10,                         // Entities visible per category
};
```

---

## State Management (Lines 20-23)

| Variable | Type | Purpose |
|----------|------|---------|
| `fullData` | Object | Complete JSON tree (never modified) |
| `currentRankOffset` | Number | Which rank to start showing (0, 10, 20...) |
| `maxEntityCount` | Number | Largest entity count in any category |

---

## Function Reference

### 1. `loadData()` (Lines 48-65)
**Purpose:** Fetches JSON and initializes visualization

```javascript
async function loadData() {
    const data = await fetch(CONFIG.dataUrl).then(r => r.json());
    fullData = data;
    maxEntityCount = countMaxEntities(data);
    buildChart(filterByRank(data, 0, 10));
}
```

---

### 2. `countMaxEntities(node)` (Lines 70-80)
**Purpose:** Find the largest entity count across all categories

```javascript
// Example: If Technology has 37 entities and Finance has 25,
// returns 37 (used for scroll bounds)
```

---

### 3. `filterByRank(node, offset, limit)` (Lines 85-102)
**Purpose:** Create a filtered copy showing only entities in rank window

| Param | Example | Meaning |
|-------|---------|---------|
| `offset` | 10 | Skip first 10 entities |
| `limit` | 10 | Show next 10 entities |

```javascript
// Input: { children: [G, A, I, M, U, N] } (sorted by popularity)
// filterByRank(node, 2, 3)
// Output: { children: [I, M, U] } (ranks 3-5)
```

---

### 4. `buildChart(data)` (Lines 121-323)
**Purpose:** Main rendering function - creates the entire SVG visualization

**Substeps:**

| Line Range | What It Does |
|------------|--------------|
| 130-131 | Create color scale from Rainbow |
| 133-142 | Create D3 hierarchy and partition layout |
| 144-151 | Configure arc generator |
| 153-159 | Create SVG container |
| 161-173 | Render arc paths |
| 175-178 | Attach click handlers |
| 180-202 | Create tooltips |
| 204-215 | Render text labels |
| 217-233 | Center circle and text |
| 238-253 | Scroll event handler |
| 255-287 | Zoom click handler |

---

### 5. `arcVisible(d)` (Lines 289-291)
**Purpose:** Determine if an arc should be rendered

```javascript
function arcVisible(d) {
    return d.y1 <= 3      // Within 3 depth levels
        && d.y0 >= 1      // Not the center hole
        && d.x1 > d.x0;   // Has angular width
}
```

---

### 6. `labelVisible(d)` (Lines 293-295)
**Purpose:** Determine if a label should be shown

```javascript
function labelVisible(d) {
    // Only show if arc area > 3% of a ring
    return arcVisible(d) && (d.y1 - d.y0) * (d.x1 - d.x0) > 0.03;
}
```

**Visual:**
```
Large arc (>3%):  [████████████ LABEL ████████████]
Small arc (<3%):  [██]  (no label, use tooltip)
```

---

### 7. `labelTransform(d)` (Lines 297-301)
**Purpose:** Calculate label position and rotation

```javascript
// 1. Calculate angle in degrees
// 2. Position at middle of arc
// 3. Rotate text to follow arc curve
// 4. Flip text on bottom half for readability
```

---

### 8. `clicked(event, p)` (Lines 256-287)
**Purpose:** Handle zoom transitions

**The Math:**
```javascript
// For each node, calculate its NEW position relative to clicked node 'p'
d.target = {
    x0: normalized_start_angle * 2π,
    x1: normalized_end_angle * 2π,
    y0: new_inner_radius,
    y1: new_outer_radius
};
```

---

## Data Properties Displayed

| Property | Where Shown | Format |
|----------|-------------|--------|
| `name` | Arc label, Breadcrumb | Plain text |
| `value` | Arc width | Determines angular size |
| `real_value` | Tooltip | "Popularity: 206 sitelinks" |
| `entity_count` | Tooltip | "📊 37 entities" |

---

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `Arrow Right` / `Down` | Next rank window |
| `Arrow Left` / `Up` | Previous rank window |
| `Home` | Reset to rank 1 |
| `Shift + Scroll` | Paginate ranks |
| `Click arc` | Zoom into category |
| `Click center` | Zoom out |

---

## Event Flow

```
User Action          → Handler              → Effect
─────────────────────────────────────────────────────
Click arc            → clicked()            → Zoom transition
Click center         → clicked(root)        → Zoom out
Shift+Scroll         → wheel handler        → Change rank window
Arrow keys           → keydown handler      → Navigate ranks
Hover                → SVG title            → Show tooltip
```
