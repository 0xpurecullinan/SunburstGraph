/**
 * Wikipedia Category Explorer - Sunburst Visualization
 * 
 * PER-ARC CAROUSEL: Children scroll within their parent's angular space.
 * Features: Click to zoom, breadcrumb navigation, hover info panel, carousel scrolling.
 */

(function() {
    'use strict';

    const CONFIG = {
        dataUrl: '../backend/sunburst_data_filtered.json',
        width: 928,
        MAX_VISIBLE_CHILDREN: 6,  // Max children shown per parent arc
        VISIBLE_DEPTH_RANGE: 3,
    };

    // DOM elements
    const chartContainer = document.getElementById('sunburst-chart');
    const loadingEl = document.getElementById('loading');
    const breadcrumbEl = document.getElementById('breadcrumb');

    // State
    let root = null;
    let currentFocus = null;
    let parentScrollOffsets = new Map(); // parentId → scroll index
    let svg = null;
    let pathGroup = null;
    let labelGroup = null;
    let radius = 0;
    let colorScale = null;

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

        colorScale = d3.scaleOrdinal(d3.quantize(d3.interpolateRainbow, data.children?.length + 1 || 2));

        // Create hierarchy
        const hierarchy = d3.hierarchy(data)
            .sum(d => d.value || 0)
            .sort((a, b) => (b.value || 0) - (a.value || 0));
        
        root = d3.partition()
            .size([2 * Math.PI, hierarchy.height + 1])
            (hierarchy);
        
        // Assign unique IDs and colors
        let nodeId = 0;
        root.each(d => {
            d._id = nodeId++;
            d.current = { x0: d.x0, x1: d.x1, y0: d.y0, y1: d.y1 };
            // Pre-compute color
            let node = d;
            while (node.depth > 1) node = node.parent;
            d._color = colorScale(node.data.name);
        });

        currentFocus = root;

        // Create SVG
        svg = d3.select(chartContainer)
            .append("svg")
            .attr("viewBox", [-width / 2, -width / 2, width, width])
            .style("font", "10px sans-serif")
            .style("max-width", "100%")
            .style("height", "auto");

        pathGroup = svg.append("g").attr("class", "arcs");
        labelGroup = svg.append("g")
            .attr("class", "labels")
            .attr("pointer-events", "none")
            .attr("text-anchor", "middle")
            .style("user-select", "none");

        // Center circle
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

        // Scroll handler - detects parent arc under mouse
        let lastScrollTime = 0;
        svg.on("wheel", function(event) {
            event.preventDefault();
            
            const now = performance.now();
            if (now - lastScrollTime < 50) return; // Throttle
            lastScrollTime = now;
            
            const parent = findParentArcUnderMouse(event);
            if (!parent || !parent.children || parent.children.length <= CONFIG.MAX_VISIBLE_CHILDREN) return;
            
            const delta = Math.sign(event.deltaY);
            const currentOffset = parentScrollOffsets.get(parent._id) || 0;
            const childCount = parent.children.length;
            const newOffset = ((currentOffset + delta) % childCount + childCount) % childCount;
            
            parentScrollOffsets.set(parent._id, newOffset);
            renderVisible();
        });

        renderVisible();
        updateBreadcrumb(root);
    }

    /**
     * Find which parent arc (with children) is under the mouse
     */
    function findParentArcUnderMouse(event) {
        const svgNode = svg.node();
        const rect = svgNode.getBoundingClientRect();
        const mouseX = event.clientX - rect.left - rect.width / 2;
        const mouseY = event.clientY - rect.top - rect.height / 2;
        
        const scaleFactor = CONFIG.width / rect.width;
        const scaledX = mouseX * scaleFactor;
        const scaledY = mouseY * scaleFactor;
        
        const distance = Math.sqrt(scaledX * scaledX + scaledY * scaledY);
        let angle = Math.atan2(scaledY, scaledX) + Math.PI / 2;
        if (angle < 0) angle += 2 * Math.PI;
        
        // Find all visible ancestors at each depth, check which one contains the angle
        const focusDepth = currentFocus.depth;
        const relativeDepth = Math.floor(distance / radius);
        
        if (relativeDepth < 1 || relativeDepth > CONFIG.VISIBLE_DEPTH_RANGE) return null;
        
        // Find node at this depth that contains the angle
        const targetDepth = focusDepth + relativeDepth;
        
        // Search for matching parent (one level up from where we're hovering)
        let candidates = [];
        root.each(d => {
            if (d.depth === targetDepth - 1 && d.children) {
                // Check if we're a descendant of current focus
                let node = d;
                while (node && node !== currentFocus) node = node.parent;
                if (node === currentFocus) {
                    candidates.push(d);
                }
            }
        });
        
        // Find parent whose children contain this angle
        for (const parent of candidates) {
            const displayPos = getDisplayPosition(parent);
            if (displayPos && angle >= displayPos.x0 && angle <= displayPos.x1) {
                return parent;
            }
        }
        
        return null;
    }

    /**
     * Get the visible children for a parent, accounting for scroll offset
     */
    function getVisibleChildren(parent) {
        if (!parent.children) return [];
        
        const allChildren = parent.children;
        const total = allChildren.length;
        
        if (total <= CONFIG.MAX_VISIBLE_CHILDREN) {
            return allChildren;
        }
        
        const offset = parentScrollOffsets.get(parent._id) || 0;
        const visible = [];
        
        for (let i = 0; i < CONFIG.MAX_VISIBLE_CHILDREN; i++) {
            visible.push(allChildren[(offset + i) % total]);
        }
        
        return visible;
    }

    /**
     * Calculate display position for a node (with carousel offset applied)
     */
    function getDisplayPosition(node) {
        if (node === currentFocus || !node.parent) {
            return node.current;
        }
        
        const parent = node.parent;
        const visibleSiblings = getVisibleChildren(parent);
        const siblingIndex = visibleSiblings.indexOf(node);
        
        if (siblingIndex === -1) {
            return null; // Not visible
        }
        
        const parentPos = getDisplayPosition(parent);
        if (!parentPos) return null;
        
        const parentSpan = parentPos.x1 - parentPos.x0;
        const childSpan = parentSpan / visibleSiblings.length;
        
        return {
            x0: parentPos.x0 + siblingIndex * childSpan,
            x1: parentPos.x0 + (siblingIndex + 1) * childSpan,
            y0: node.current.y0,
            y1: node.current.y1,
        };
    }

    /**
     * Get all nodes that should be rendered
     */
    function getVisibleNodes() {
        const focusDepth = currentFocus.depth;
        const result = [];
        
        function traverse(node) {
            const relativeDepth = node.depth - focusDepth;
            
            if (relativeDepth < 1 || relativeDepth > CONFIG.VISIBLE_DEPTH_RANGE) {
                return;
            }
            
            // Check if this node is a visible child of its parent
            if (node.parent) {
                const visibleSiblings = getVisibleChildren(node.parent);
                if (!visibleSiblings.includes(node)) {
                    return; // Not in visible window
                }
            }
            
            result.push(node);
            
            // Traverse visible children
            const visibleChildren = getVisibleChildren(node);
            visibleChildren.forEach(child => traverse(child));
        }
        
        // Start from focus's visible children
        const focusChildren = getVisibleChildren(currentFocus);
        focusChildren.forEach(child => traverse(child));
        
        return result;
    }

    /**
     * Render visible arcs
     */
    function renderVisible() {
        const visibleNodes = getVisibleNodes();
        
        const arc = d3.arc()
            .startAngle(d => {
                const pos = getDisplayPosition(d);
                return pos ? pos.x0 : 0;
            })
            .endAngle(d => {
                const pos = getDisplayPosition(d);
                return pos ? pos.x1 : 0;
            })
            .padAngle(0.005)
            .padRadius(radius * 1.5)
            .innerRadius(d => d.current.y0 * radius)
            .outerRadius(d => Math.max(d.current.y0 * radius, d.current.y1 * radius - 1));

        // Update arcs
        const paths = pathGroup.selectAll("path")
            .data(visibleNodes, d => d._id);

        paths.exit().remove();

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

        entering.merge(paths)
            .attr("d", arc);

        entering.append("title")
            .text(d => d.ancestors().map(n => n.data.name).reverse().join(" › "));

        // Update labels
        const labels = labelGroup.selectAll("text")
            .data(visibleNodes.filter(d => {
                const pos = getDisplayPosition(d);
                if (!pos) return false;
                return (pos.y1 - pos.y0) * (pos.x1 - pos.x0) > 0.03;
            }), d => d._id);

        labels.exit().remove();

        labels.enter()
            .append("text")
            .attr("dy", "0.35em")
            .merge(labels)
            .attr("transform", d => labelTransform(d))
            .text(d => d.data.name);
    }

    function labelTransform(d) {
        const pos = getDisplayPosition(d);
        if (!pos) return "";
        const x = ((pos.x0 + pos.x1) / 2) * 180 / Math.PI;
        const y = (pos.y0 + pos.y1) / 2 * radius;
        return `rotate(${x - 90}) translate(${y},0) rotate(${x < 180 ? 0 : 180})`;
    }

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

        // Clear scroll offsets for cleaner view
        parentScrollOffsets.clear();

        const t = svg.transition().duration(750);

        t.on("end", () => {
            root.each(d => d.current = d.target);
            renderVisible();
        });

        updateBreadcrumb(target);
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
        if (statType) statType.textContent = node.children ? `Category (${node.children.length} sub)` : 'Leaf';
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
