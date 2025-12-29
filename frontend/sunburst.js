/**
 * Wikipedia Category Explorer - Sunburst Visualization
 * 
 * VIRTUALIZED RENDERING: Only renders visible arcs for smooth scrolling.
 * Features: Click to zoom, breadcrumb navigation, hover info panel, ring scrolling.
 */

(function() {
    'use strict';

    const CONFIG = {
        dataUrl: '../backend/sunburst_data_filtered.json',
        width: 928,
        SCROLL_SENSITIVITY: 0.003,
        VISIBLE_DEPTH_RANGE: 3,  // Show 3 rings at a time
    };

    // DOM elements
    const chartContainer = document.getElementById('sunburst-chart');
    const loadingEl = document.getElementById('loading');
    const breadcrumbEl = document.getElementById('breadcrumb');

    // State
    let root = null;
    let currentFocus = null;  // The currently zoomed/focused node
    let ringOffsets = {};     // Angular offset per depth for scrolling
    let colorScale = null;
    let svg = null;
    let pathGroup = null;
    let labelGroup = null;
    let radius = 0;

    // Load and display data
    async function loadData() {
        try {
            const response = await fetch(CONFIG.dataUrl);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const data = await response.json();
            initChart(data);
        } catch (error) {
            console.error('Error loading data:', error);
            loadingEl.innerHTML = `
                <p style="color: var(--text-secondary);">
                    ⚠️ Failed to load data.<br>
                    <small>Run: <code style="color: var(--accent-primary);">python backend/wikipedia_category_fetcher.py</code></small>
                </p>
            `;
        }
    }

    function initChart(data) {
        chartContainer.innerHTML = '';
        loadingEl.classList.add('hidden');

        const width = CONFIG.width;
        radius = width / 6;

        // Color scale - store on each node for consistency
        colorScale = d3.scaleOrdinal(d3.quantize(d3.interpolateRainbow, data.children?.length + 1 || 2));

        // Create hierarchy
        const hierarchy = d3.hierarchy(data)
            .sum(d => d.value || 0)
            .sort((a, b) => (b.value || 0) - (a.value || 0));
        
        root = d3.partition()
            .size([2 * Math.PI, hierarchy.height + 1])
            (hierarchy);
        
        // Initialize each node
        root.each(d => {
            d.current = { x0: d.x0, x1: d.x1, y0: d.y0, y1: d.y1 };
            // Pre-compute color based on root ancestor
            let node = d;
            while (node.depth > 1) node = node.parent;
            d._color = colorScale(node.data.name);
        });

        currentFocus = root;
        
        // Initialize ring offsets
        for (let i = 0; i <= hierarchy.height; i++) {
            ringOffsets[i] = 0;
        }

        // Create SVG
        svg = d3.select(chartContainer)
            .append("svg")
            .attr("viewBox", [-width / 2, -width / 2, width, width])
            .style("font", "10px sans-serif")
            .style("max-width", "100%")
            .style("height", "auto");

        // Groups for paths and labels
        pathGroup = svg.append("g").attr("class", "arcs");
        labelGroup = svg.append("g")
            .attr("class", "labels")
            .attr("pointer-events", "none")
            .attr("text-anchor", "middle")
            .style("user-select", "none");

        // Center circle (click to zoom out)
        svg.append("circle")
            .attr("r", radius)
            .attr("fill", "none")
            .attr("pointer-events", "all")
            .style("cursor", "pointer")
            .on("click", () => zoomTo(currentFocus.parent || root));

        svg.append("text")
            .attr("text-anchor", "middle")
            .attr("dy", "0.35em")
            .attr("fill", "var(--text-secondary)")
            .attr("font-size", "12px")
            .attr("pointer-events", "none")
            .text("Click center to zoom out");

        // Scroll handler
        let lastScrollTime = 0;
        svg.on("wheel", function(event) {
            event.preventDefault();
            
            const now = performance.now();
            if (now - lastScrollTime < 16) return;
            lastScrollTime = now;
            
            const depth = getHoverDepth(event);
            if (depth < 1 || depth > CONFIG.VISIBLE_DEPTH_RANGE) return;
            
            const actualDepth = currentFocus.depth + depth;
            const delta = event.deltaY * CONFIG.SCROLL_SENSITIVITY;
            ringOffsets[actualDepth] = (ringOffsets[actualDepth] || 0) + delta;
            
            renderVisible();
        });

        // Initial render
        renderVisible();
        updateBreadcrumb(root);
    }

    /**
     * Get which depth ring the mouse is hovering over (1, 2, or 3 from center)
     */
    function getHoverDepth(event) {
        const svgNode = svg.node();
        const rect = svgNode.getBoundingClientRect();
        const mouseX = event.clientX - rect.left - rect.width / 2;
        const mouseY = event.clientY - rect.top - rect.height / 2;
        const distance = Math.sqrt(mouseX * mouseX + mouseY * mouseY);
        const scaleFactor = CONFIG.width / rect.width;
        return Math.floor(distance * scaleFactor / radius) + 1;
    }

    /**
     * Filter to only nodes visible in current view
     */
    function getVisibleNodes() {
        const focusDepth = currentFocus.depth;
        return root.descendants().filter(d => {
            // Must be within visible depth range
            const relativeDepth = d.depth - focusDepth;
            if (relativeDepth < 1 || relativeDepth > CONFIG.VISIBLE_DEPTH_RANGE) return false;
            
            // Must have non-zero angular width
            const current = d.current;
            if (current.x1 <= current.x0) return false;
            
            // Must be a descendant of current focus
            let node = d;
            while (node && node !== currentFocus) node = node.parent;
            return node === currentFocus;
        });
    }

    /**
     * Create arc generator with scroll offset applied
     */
    function createArc() {
        return d3.arc()
            .startAngle(d => {
                const offset = ringOffsets[d.depth] || 0;
                return normalizeAngle(d.current.x0 + offset);
            })
            .endAngle(d => {
                const offset = ringOffsets[d.depth] || 0;
                let end = normalizeAngle(d.current.x1 + offset);
                const start = normalizeAngle(d.current.x0 + offset);
                // Handle wrap-around
                if (end < start) end += 2 * Math.PI;
                return end;
            })
            .padAngle(d => Math.min((d.current.x1 - d.current.x0) / 2, 0.005))
            .padRadius(radius * 1.5)
            .innerRadius(d => d.current.y0 * radius)
            .outerRadius(d => Math.max(d.current.y0 * radius, d.current.y1 * radius - 1));
    }

    function normalizeAngle(angle) {
        const TWO_PI = 2 * Math.PI;
        return ((angle % TWO_PI) + TWO_PI) % TWO_PI;
    }

    /**
     * Render only visible arcs - the core virtualization
     */
    function renderVisible() {
        const visibleNodes = getVisibleNodes();
        const arc = createArc();

        // Update arcs using D3 data join
        const paths = pathGroup.selectAll("path")
            .data(visibleNodes, d => d.data.name + '_' + d.depth);

        // Exit
        paths.exit().remove();

        // Enter
        const entering = paths.enter()
            .append("path")
            .attr("fill", d => d._color)
            .attr("fill-opacity", d => d.children ? 0.6 : 0.4)
            .style("cursor", d => d.children ? "pointer" : "default")
            .on("click", (event, d) => {
                if (d.children) zoomTo(d);
            })
            .on("mouseover", (event, d) => updateInfoPanel(d))
            .on("mouseout", () => updateInfoPanel(null));

        // Update + Enter
        entering.merge(paths)
            .attr("d", arc);

        // Tooltips
        entering.append("title")
            .text(d => {
                const ancestors = d.ancestors().map(d => d.data.name).reverse().join(" › ");
                return ancestors;
            });

        // Update labels
        const labels = labelGroup.selectAll("text")
            .data(visibleNodes.filter(d => labelVisible(d.current)), d => d.data.name + '_' + d.depth);

        labels.exit().remove();

        labels.enter()
            .append("text")
            .attr("dy", "0.35em")
            .merge(labels)
            .attr("transform", d => labelTransform(d))
            .text(d => d.data.name);
    }

    /**
     * Zoom to a specific node
     */
    function zoomTo(target) {
        currentFocus = target;

        // Calculate new positions relative to target
        root.each(d => {
            d.target = {
                x0: Math.max(0, Math.min(1, (d.x0 - target.x0) / (target.x1 - target.x0))) * 2 * Math.PI,
                x1: Math.max(0, Math.min(1, (d.x1 - target.x0) / (target.x1 - target.x0))) * 2 * Math.PI,
                y0: Math.max(0, d.y0 - target.depth),
                y1: Math.max(0, d.y1 - target.depth)
            };
        });

        // Reset ring offsets for new view
        Object.keys(ringOffsets).forEach(k => ringOffsets[k] = 0);

        // Animate transition
        const arc = createArc();
        const t = svg.transition().duration(750);

        pathGroup.selectAll("path")
            .transition(t)
            .tween("data", d => {
                const i = d3.interpolate(d.current, d.target);
                return time => { d.current = i(time); };
            })
            .attrTween("d", d => () => arc(d));

        labelGroup.selectAll("text")
            .transition(t)
            .attrTween("transform", d => () => labelTransform(d));

        // After transition, re-render with new visible set
        t.on("end", () => {
            root.each(d => d.current = d.target);
            renderVisible();
        });

        updateBreadcrumb(target);
    }

    function labelVisible(d) {
        return d.y1 <= CONFIG.VISIBLE_DEPTH_RANGE && d.y0 >= 1 && 
               (d.y1 - d.y0) * (d.x1 - d.x0) > 0.03;
    }

    function labelTransform(d) {
        const offset = ringOffsets[d.depth] || 0;
        const x0 = d.current.x0 + offset;
        const x1 = d.current.x1 + offset;
        const x = ((x0 + x1) / 2) * 180 / Math.PI;
        const y = (d.current.y0 + d.current.y1) / 2 * radius;
        return `rotate(${x - 90}) translate(${y},0) rotate(${x < 180 ? 0 : 180})`;
    }

    function updateInfoPanel(node) {
        const statName = document.getElementById('stat-name');
        const statType = document.getElementById('stat-type');
        const statDepth = document.getElementById('stat-depth');

        if (!node) {
            if (statName) statName.textContent = '—';
            if (statType) statType.textContent = '—';
            if (statDepth) statDepth.textContent = '—';
            return;
        }

        if (statName) statName.textContent = node.data.name;
        if (statType) statType.textContent = node.children ? 'Category' : 'Leaf';
        if (statDepth) statDepth.textContent = node.depth;
    }

    function updateBreadcrumb(node) {
        if (!breadcrumbEl) return;
        
        breadcrumbEl.innerHTML = '';
        
        if (node) {
            const ancestors = node.ancestors().reverse();
            ancestors.forEach((n, i) => {
                if (i > 0) {
                    const sep = document.createElement('span');
                    sep.className = 'breadcrumb-separator';
                    sep.textContent = '›';
                    breadcrumbEl.appendChild(sep);
                }
                
                const item = document.createElement('span');
                item.className = 'breadcrumb-item' + (i === ancestors.length - 1 ? ' active' : '');
                item.textContent = n.data.name;
                item.style.cursor = 'pointer';
                item.onclick = () => zoomTo(n);
                breadcrumbEl.appendChild(item);
            });
        }
    }

    document.addEventListener('DOMContentLoaded', loadData);
})();
