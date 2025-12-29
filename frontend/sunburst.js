/**
 * Wikipedia Category Explorer - Sunburst Visualization
 * 
 * PER-ARC CAROUSEL: Children scroll within their parent's angular space.
 * Features: Click to zoom, breadcrumb navigation, hover info panel, carousel scrolling.
 * 
 * OPTIMIZED: requestAnimationFrame batching, smooth animations, enhanced UX
 */

(function() {
    'use strict';

    const CONFIG = {
        dataUrl: '../backend/sunburst_data_filtered.json',
        width: 928,
        MAX_VISIBLE_CHILDREN: 6,
        VISIBLE_DEPTH_RANGE: 3,
        SCROLL_THROTTLE_MS: 30,      // Faster scroll response
        ANIMATION_DURATION: 750,
    };

    // DOM elements
    const chartContainer = document.getElementById('sunburst-chart');
    const loadingEl = document.getElementById('loading');
    const breadcrumbEl = document.getElementById('breadcrumb');

    // State
    let root = null;
    let currentFocus = null;
    let parentScrollOffsets = new Map();
    let svg = null;
    let pathGroup = null;
    let labelGroup = null;
    let indicatorGroup = null;
    let radius = 0;
    let colorScale = null;
    let hoveredNode = null;
    let rafPending = false;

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
            // Pre-compute color with slight saturation boost
            let node = d;
            while (node.depth > 1) node = node.parent;
            d._color = colorScale(node.data.name);
            d._hoverColor = d3.color(d._color).brighter(0.3).toString();
        });

        currentFocus = root;

        // Create SVG with hardware acceleration hint
        svg = d3.select(chartContainer)
            .append("svg")
            .attr("viewBox", [-width / 2, -width / 2, width, width])
            .style("font", "10px 'Inter', sans-serif")
            .style("max-width", "100%")
            .style("height", "auto")
            .style("will-change", "transform");

        // Define filters for glow effects
        const defs = svg.append("defs");
        
        // Glow filter for hover
        const glowFilter = defs.append("filter")
            .attr("id", "glow")
            .attr("x", "-50%")
            .attr("y", "-50%")
            .attr("width", "200%")
            .attr("height", "200%");
        glowFilter.append("feGaussianBlur")
            .attr("stdDeviation", "3")
            .attr("result", "blur");
        glowFilter.append("feMerge")
            .selectAll("feMergeNode")
            .data(["blur", "SourceGraphic"])
            .join("feMergeNode")
            .attr("in", d => d);

        // Scrollable indicator glow
        const scrollGlow = defs.append("filter")
            .attr("id", "scroll-glow")
            .attr("x", "-20%")
            .attr("y", "-20%")
            .attr("width", "140%")
            .attr("height", "140%");
        scrollGlow.append("feGaussianBlur")
            .attr("stdDeviation", "2")
            .attr("result", "blur");
        scrollGlow.append("feMerge")
            .selectAll("feMergeNode")
            .data(["blur", "SourceGraphic"])
            .join("feMergeNode")
            .attr("in", d => d);

        // Layer order: indicators (bottom) → arcs → labels (top)
        indicatorGroup = svg.append("g").attr("class", "indicators");
        pathGroup = svg.append("g").attr("class", "arcs");
        labelGroup = svg.append("g")
            .attr("class", "labels")
            .attr("pointer-events", "none")
            .attr("text-anchor", "middle")
            .style("user-select", "none");

        // Center circle with gradient
        const centerGradient = defs.append("radialGradient")
            .attr("id", "center-gradient");
        centerGradient.append("stop")
            .attr("offset", "0%")
            .attr("stop-color", "rgba(99, 102, 241, 0.15)");
        centerGradient.append("stop")
            .attr("offset", "100%")
            .attr("stop-color", "rgba(99, 102, 241, 0)");

        svg.append("circle")
            .attr("r", radius)
            .attr("fill", "url(#center-gradient)")
            .attr("stroke", "rgba(99, 102, 241, 0.3)")
            .attr("stroke-width", 1)
            .attr("pointer-events", "all")
            .style("cursor", "pointer")
            .style("transition", "all 0.2s ease")
            .on("mouseenter", function() {
                d3.select(this).attr("stroke", "rgba(99, 102, 241, 0.6)");
            })
            .on("mouseleave", function() {
                d3.select(this).attr("stroke", "rgba(99, 102, 241, 0.3)");
            })
            .on("click", () => zoomTo(currentFocus.parent || root));

        svg.append("text")
            .attr("text-anchor", "middle")
            .attr("dy", "0.35em")
            .attr("fill", "rgba(160, 160, 176, 0.8)")
            .attr("font-size", "11px")
            .attr("font-weight", "400")
            .attr("pointer-events", "none")
            .text("↑ Zoom out");

        // Optimized scroll handler with RAF batching
        let lastScrollTime = 0;
        let pendingScroll = null;

        svg.on("wheel", function(event) {
            event.preventDefault();
            
            const now = performance.now();
            if (now - lastScrollTime < CONFIG.SCROLL_THROTTLE_MS) return;
            lastScrollTime = now;
            
            const parent = findParentArcUnderMouse(event);
            if (!parent || !parent.children || parent.children.length <= CONFIG.MAX_VISIBLE_CHILDREN) return;
            
            const delta = Math.sign(event.deltaY);
            const currentOffset = parentScrollOffsets.get(parent._id) || 0;
            const childCount = parent.children.length;
            const newOffset = ((currentOffset + delta) % childCount + childCount) % childCount;
            
            parentScrollOffsets.set(parent._id, newOffset);
            scheduleRender();
        });

        renderVisible();
        updateBreadcrumb(root);
        updateScrollHint();
    }

    /**
     * RAF-batched rendering for smooth performance
     */
    function scheduleRender() {
        if (!rafPending) {
            rafPending = true;
            requestAnimationFrame(() => {
                renderVisible();
                rafPending = false;
            });
        }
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
        
        const focusDepth = currentFocus.depth;
        const relativeDepth = Math.floor(distance / radius);
        
        if (relativeDepth < 1 || relativeDepth > CONFIG.VISIBLE_DEPTH_RANGE) return null;
        
        const targetDepth = focusDepth + relativeDepth;
        
        let candidates = [];
        root.each(d => {
            if (d.depth === targetDepth - 1 && d.children) {
                let node = d;
                while (node && node !== currentFocus) node = node.parent;
                if (node === currentFocus) {
                    candidates.push(d);
                }
            }
        });
        
        for (const parent of candidates) {
            const displayPos = getDisplayPosition(parent);
            if (displayPos && angle >= displayPos.x0 && angle <= displayPos.x1) {
                return parent;
            }
        }
        
        return null;
    }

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

    function getDisplayPosition(node) {
        if (node === currentFocus || !node.parent) {
            return node.current;
        }
        
        const parent = node.parent;
        const visibleSiblings = getVisibleChildren(parent);
        const siblingIndex = visibleSiblings.indexOf(node);
        
        if (siblingIndex === -1) {
            return null;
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

    function getVisibleNodes() {
        const focusDepth = currentFocus.depth;
        const result = [];
        
        function traverse(node) {
            const relativeDepth = node.depth - focusDepth;
            
            if (relativeDepth < 1 || relativeDepth > CONFIG.VISIBLE_DEPTH_RANGE) {
                return;
            }
            
            if (node.parent) {
                const visibleSiblings = getVisibleChildren(node.parent);
                if (!visibleSiblings.includes(node)) {
                    return;
                }
            }
            
            result.push(node);
            
            const visibleChildren = getVisibleChildren(node);
            visibleChildren.forEach(child => traverse(child));
        }
        
        const focusChildren = getVisibleChildren(currentFocus);
        focusChildren.forEach(child => traverse(child));
        
        return result;
    }

    /**
     * Check if a node is scrollable (has more children than visible)
     */
    function isScrollable(node) {
        return node.children && node.children.length > CONFIG.MAX_VISIBLE_CHILDREN;
    }

    /**
     * Get scroll progress for a node (offset/total)
     */
    function getScrollProgress(node) {
        if (!isScrollable(node)) return null;
        const offset = parentScrollOffsets.get(node._id) || 0;
        return {
            current: offset + 1,
            total: node.children.length,
        };
    }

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
            .padAngle(0.008)
            .padRadius(radius * 1.5)
            .innerRadius(d => d.current.y0 * radius)
            .outerRadius(d => Math.max(d.current.y0 * radius, d.current.y1 * radius - 2));

        // Update arcs with smooth transitions
        const paths = pathGroup.selectAll("path")
            .data(visibleNodes, d => d._id);

        paths.exit()
            .transition()
            .duration(150)
            .attr("fill-opacity", 0)
            .remove();

        const entering = paths.enter()
            .append("path")
            .attr("fill", d => d._color)
            .attr("fill-opacity", 0)
            .style("cursor", d => d.children ? "pointer" : "default")
            .style("transition", "filter 0.15s ease")
            .on("click", (event, d) => {
                if (d.children) zoomTo(d);
            })
            .on("mouseenter", function(event, d) {
                hoveredNode = d;
                d3.select(this)
                    .attr("fill", d._hoverColor)
                    .attr("filter", "url(#glow)");
                updateInfoPanel(d);
            })
            .on("mouseleave", function(event, d) {
                hoveredNode = null;
                d3.select(this)
                    .attr("fill", d._color)
                    .attr("filter", null);
                updateInfoPanel(null);
            });

        entering.merge(paths)
            .attr("d", arc)
            .transition()
            .duration(150)
            .attr("fill-opacity", d => d.children ? 0.7 : 0.5);

        // Update tooltips
        entering.append("title")
            .text(d => {
                const path = d.ancestors().map(n => n.data.name).reverse().join(" › ");
                if (isScrollable(d)) {
                    const progress = getScrollProgress(d);
                    return `${path}\n\n⚡ Scroll to browse ${d.children.length} subcategories`;
                }
                return path;
            });

        // Render scroll indicators for scrollable arcs
        renderScrollIndicators(visibleNodes);

        // Update labels with better visibility
        const labels = labelGroup.selectAll("text")
            .data(visibleNodes.filter(d => {
                const pos = getDisplayPosition(d);
                if (!pos) return false;
                return (pos.y1 - pos.y0) * (pos.x1 - pos.x0) > 0.025;
            }), d => d._id);

        labels.exit().remove();

        labels.enter()
            .append("text")
            .attr("dy", "0.35em")
            .attr("fill", "#fff")
            .attr("font-weight", "500")
            .style("text-shadow", "0 1px 3px rgba(0,0,0,0.8)")
            .merge(labels)
            .attr("transform", d => labelTransform(d))
            .attr("font-size", d => {
                const pos = getDisplayPosition(d);
                const span = pos ? (pos.x1 - pos.x0) : 0;
                return span > 0.3 ? "11px" : "9px";
            })
            .text(d => {
                const pos = getDisplayPosition(d);
                const span = pos ? (pos.x1 - pos.x0) : 0;
                const name = d.data.name;
                // Truncate long names for small arcs
                if (span < 0.15 && name.length > 12) {
                    return name.substring(0, 10) + "…";
                }
                return name;
            });
    }

    /**
     * Render scroll indicators for scrollable parent arcs
     */
    function renderScrollIndicators(visibleNodes) {
        const scrollableParents = visibleNodes.filter(d => isScrollable(d));
        
        const indicators = indicatorGroup.selectAll(".scroll-indicator")
            .data(scrollableParents, d => d._id);
        
        indicators.exit().remove();
        
        const entering = indicators.enter()
            .append("g")
            .attr("class", "scroll-indicator");
        
        // Progress arc (thin line at outer edge of parent arc)
        entering.append("path")
            .attr("class", "progress-arc")
            .attr("fill", "none")
            .attr("stroke", "rgba(99, 102, 241, 0.6)")
            .attr("stroke-width", 2)
            .attr("filter", "url(#scroll-glow)");
        
        // Update progress arcs
        entering.merge(indicators).select(".progress-arc")
            .attr("d", d => {
                const pos = getDisplayPosition(d);
                if (!pos) return "";
                
                const progress = getScrollProgress(d);
                const progressRatio = progress.current / progress.total;
                const progressSpan = (pos.x1 - pos.x0) * progressRatio;
                
                const progressArc = d3.arc()
                    .startAngle(pos.x0)
                    .endAngle(pos.x0 + progressSpan)
                    .innerRadius(d.current.y1 * radius + 2)
                    .outerRadius(d.current.y1 * radius + 4);
                
                return progressArc();
            });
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
        
        root.each(d => {
            d.target = {
                x0: Math.max(0, Math.min(1, (d.x0 - target.x0) / (target.x1 - target.x0))) * 2 * Math.PI,
                x1: Math.max(0, Math.min(1, (d.x1 - target.x0) / (target.x1 - target.x0))) * 2 * Math.PI,
                y0: Math.max(0, d.y0 - target.depth),
                y1: Math.max(0, d.y1 - target.depth)
            };
        });

        parentScrollOffsets.clear();

        const t = svg.transition().duration(CONFIG.ANIMATION_DURATION);

        t.on("end", () => {
            root.each(d => d.current = d.target);
            renderVisible();
        });

        updateBreadcrumb(target);
        updateScrollHint();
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
        
        if (statType) {
            if (node.children) {
                const scrollInfo = isScrollable(node) ? ' ⚡' : '';
                statType.textContent = `Category (${node.children.length} sub)${scrollInfo}`;
            } else {
                statType.textContent = 'Leaf';
            }
        }
        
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

    function updateScrollHint() {
        const hintEl = document.querySelector('.hint');
        if (hintEl) {
            hintEl.innerHTML = 'Hover to see details<br><small style="opacity:0.7">⚡ Scroll on arcs to browse more</small>';
        }
    }

    document.addEventListener('DOMContentLoaded', loadData);
})();
