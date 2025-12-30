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
        dataUrl: '/api/categories/root',
        width: 928,
        MAX_VISIBLE_CHILDREN: 6,
        VISIBLE_DEPTH_RANGE: 2,
        SCROLL_THROTTLE_MS: 30,      // Faster scroll response
        ANIMATION_DURATION: 350,  // Reduced from 750ms for snappier UX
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
    
    // Performance: Cache for getDisplayPosition results
    let displayPositionCache = new Map();
    
    /**
     * Clear the display position cache (call on zoom/scroll)
     */
    function clearDisplayCache() {
        displayPositionCache.clear();
    }
    
    // ===== API CLIENT FOR LAZY LOADING =====
    const API_BASE = '/api/categories';
    
    /**
     * Fetch subcategories for a category from the API
     */
    async function fetchCategoryChildren(categoryName) {
        try {
            const resp = await fetch(`${API_BASE}/${encodeURIComponent(categoryName)}/children`);
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            return await resp.json();
        } catch (e) {
            console.error(`Failed to fetch children for ${categoryName}:`, e);
            return null;
        }
    }
    
    /**
     * Fetch articles in a category from the API
     */
    async function fetchCategoryArticles(categoryName, limit = 50, offset = 0) {
        try {
            const resp = await fetch(`${API_BASE}/${encodeURIComponent(categoryName)}/articles?limit=${limit}&offset=${offset}`);
            if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
            return await resp.json();
        } catch (e) {
            console.error(`Failed to fetch articles for ${categoryName}:`, e);
            return null;
        }
    }
    
    /**
     * Expand a node by fetching its children from the API
     */
    async function expandNode(node) {
        if (node.isLoading || !node.data._expandable || node.children) return false;
        node.isLoading = true;
        
        const categoryName = node.data.name;
        console.log(`🔄 Expanding: ${categoryName}`);
        
        const data = await fetchCategoryChildren(categoryName);
        if (!data || !data.children || data.children.length === 0) {
            node.isLoading = false;
            node.data._expandable = false;  // Mark as leaf
            return false;
        }
        
        // Convert API response to D3 hierarchy nodes
        const newChildren = data.children.map(child => ({
            name: child.name,
            value: 1,
            _expandable: child.hasChildren
        }));
        
        // Add children to the node's data
        node.data.children = newChildren;
        
        // Create hierarchy for new children to attach them
        const childHierarchies = newChildren.map(childData => {
            const childNode = d3.hierarchy(childData);
            childNode.parent = node;
            childNode.depth = node.depth + 1;
            return childNode;
        });
        
        node.children = childHierarchies;
        node.data._expandable = false;  // No longer expandable (now expanded)
        
        // RE-CALCULATE ENTIRE LAYOUT
        // This ensures the parent wedge grows to accommodate children
        // and all coordinates (x0, x1) remain consistent for zooming.
        root.sum(d => d.value || 1);
        
        // Re-run partition layout
        d3.partition()
            .size([2 * Math.PI, root.height + 1])
            (root);
            
        // Re-assign IDs and Colors to new nodes
        // (Existing nodes keep their state, but need to re-verify IDs if we want persistency)
        // Actually, we just need to property set props for new children
        let maxId = 0;
        root.each(d => {
            if (d._id > maxId) maxId = d._id;
        });
        
        childHierarchies.forEach((child, i) => {
            child._id = maxId + 1 + i;
            child.current = { x0: child.x0, x1: child.x1, y0: child.y0, y1: child.y1 };
            
            // Assign color based on top-level parent
            let ancestor = child;
            while (ancestor.depth > 1) ancestor = ancestor.parent;
            child._color = colorScale(ancestor.data.name);
            child._hoverColor = d3.color(child._color).brighter(0.3).toString();
        });
        
        // Update 'current' for ALL nodes (target for tweening)
        // We need to update d.current to match the NEW layout positions
        // so that the zoom transition knows where to go.
        // BUT: If we are zoomed in, we don't want everything jumping around?
        // Actually, renderVisible uses d.current. 
        // If we change d.x0/x1, we must update d.current instantly?
        root.each(d => {
             d.current = { x0: d.x0, x1: d.x1, y0: d.y0, y1: d.y1 };
        });

        clearDisplayCache();
        node.isLoading = false;
        
        console.log(`✅ Expanded ${categoryName}: ${childHierarchies.length} children`);
        return true;
    }
    
    
    
    /**
     * OPTIMIZED: Get descendants of a node up to maxDepth (avoids iterating all 13K nodes)
     */
    function descendantsOf(node, maxDepth = Infinity) {
        const result = [];
        const targetMaxDepth = node.depth + maxDepth;
        
        function traverse(n) {
            if (n.depth > targetMaxDepth) return;
            result.push(n);
            if (n.children) {
                for (const child of n.children) {
                    traverse(child);
                }
            }
        }
        
        traverse(node);
        return result;
    }

    async function loadData() {
        try {
            const response = await fetch(CONFIG.dataUrl);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const data = await response.json();
            initChart(data);
        } catch (error) {
            console.error('Error loading data:', error);
            if (loadingEl) {
                loadingEl.innerHTML = `
                    <p style="color: var(--text-secondary);">
                        ⚠️ Failed to load data.<br>
                        <small>Run: <code style="color: var(--accent-primary);">python backend/wikipedia_category_fetcher.py</code></small>
                    </p>
                `;
            }
        }
    }

    function initChart(data) {
        if (!chartContainer) {
            console.error('Chart container element not found');
            return;
        }
        chartContainer.innerHTML = '';
        loadingEl?.classList.add('hidden');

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

        // Glow filters removed for performance
        const defs = svg.append("defs");
        // indicatorGroup = svg.append("g").attr("class", "indicators");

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
            clearDisplayCache();  // Invalidate cache on scroll
            // Render immediately without transition for scroll
            renderVisible(true); 
        });

        // ===== TOUCH GESTURE SUPPORT FOR iOS =====
        let touchStartX = 0;
        let touchStartY = 0;
        let touchStartTime = 0;
        let longPressTimeout = null;
        let isSwiping = false;
        const SWIPE_THRESHOLD = 30;  // Minimum pixels for swipe detection
        const LONG_PRESS_DURATION = 500;  // ms for long-press (hover equivalent)

        svg.on("touchstart", function(event) {
            if (event.touches.length !== 1) return;
            
            const touch = event.touches[0];
            touchStartX = touch.clientX;
            touchStartY = touch.clientY;
            touchStartTime = performance.now();
            isSwiping = false;
            
            // Start long-press timer for hover info
            const touchEvent = { clientX: touch.clientX, clientY: touch.clientY };
            longPressTimeout = setTimeout(() => {
                const nodeUnderTouch = findNodeUnderTouch(touchEvent);
                if (nodeUnderTouch) {
                    updateInfoPanel(nodeUnderTouch);
                    // Haptic feedback if available
                    if (navigator.vibrate) navigator.vibrate(10);
                }
            }, LONG_PRESS_DURATION);
        });

        svg.on("touchmove", function(event) {
            if (event.touches.length !== 1) return;
            
            const touch = event.touches[0];
            const deltaX = touch.clientX - touchStartX;
            const deltaY = touch.clientY - touchStartY;
            
            // Cancel long-press if moving
            if (Math.abs(deltaX) > 10 || Math.abs(deltaY) > 10) {
                clearTimeout(longPressTimeout);
                isSwiping = true;
            }
            
            // Prevent page scroll when interacting with chart
            event.preventDefault();
        }, { passive: false });

        svg.on("touchend", function(event) {
            clearTimeout(longPressTimeout);
            
            if (event.changedTouches.length !== 1) return;
            
            const touch = event.changedTouches[0];
            const deltaX = touch.clientX - touchStartX;
            const deltaY = touch.clientY - touchStartY;
            const duration = performance.now() - touchStartTime;
            
            // Horizontal swipe on arc = carousel scroll
            if (Math.abs(deltaX) > SWIPE_THRESHOLD && Math.abs(deltaX) > Math.abs(deltaY)) {
                const touchEvent = { clientX: touchStartX, clientY: touchStartY };
                const parent = findParentArcUnderTouch(touchEvent);
                
                if (parent && parent.children && parent.children.length > CONFIG.MAX_VISIBLE_CHILDREN) {
                    const scrollDelta = deltaX > 0 ? -1 : 1;  // Swipe right = previous, left = next
                    const currentOffset = parentScrollOffsets.get(parent._id) || 0;
                    const childCount = parent.children.length;
                    const newOffset = ((currentOffset + scrollDelta) % childCount + childCount) % childCount;
                    
                    parentScrollOffsets.set(parent._id, newOffset);
                    clearDisplayCache();
                    renderVisible(true);
                    
                    // Haptic feedback
                    if (navigator.vibrate) navigator.vibrate(5);
                }
                return;
            }
            
            // Quick tap = zoom or show entities
            if (!isSwiping && duration < 300 && Math.abs(deltaX) < 10 && Math.abs(deltaY) < 10) {
                const touchEvent = { clientX: touch.clientX, clientY: touch.clientY };
                const tappedNode = findNodeUnderTouch(touchEvent);
                
                if (tappedNode) {
                    if (tappedNode.children) {
                        zoomTo(tappedNode);
                    } else if (tappedNode.data.entities && tappedNode.data.entities.length > 0) {
                        showEntityPanel(tappedNode);
                    }
                } else {
                    // Tapped center = zoom out
                    const svgNode = svg.node();
                    const rect = svgNode.getBoundingClientRect();
                    const centerX = rect.left + rect.width / 2;
                    const centerY = rect.top + rect.height / 2;
                    const distToCenter = Math.sqrt(
                        Math.pow(touch.clientX - centerX, 2) + 
                        Math.pow(touch.clientY - centerY, 2)
                    );
                    const scaleFactor = CONFIG.width / rect.width;
                    
                    if (distToCenter * scaleFactor < radius) {
                        zoomTo(currentFocus.parent || root);
                    }
                }
            }
            
            // Clear info panel after lift
            setTimeout(() => updateInfoPanel(null), 100);
        });

        // Prevent pinch-zoom on the chart area
        svg.on("gesturestart", (event) => event.preventDefault());
        svg.on("gesturechange", (event) => event.preventDefault());
        svg.on("gestureend", (event) => event.preventDefault());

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
        
        // OPTIMIZED: Only iterate descendants of currentFocus instead of all 13K nodes
        const candidates = [];
        const focusDescendants = descendantsOf(currentFocus, CONFIG.VISIBLE_DEPTH_RANGE + 1);
        for (const d of focusDescendants) {
            if (d.depth === targetDepth - 1 && d.children) {
                candidates.push(d);
            }
        }
        
        for (const parent of candidates) {
            const displayPos = getDisplayPosition(parent);
            if (displayPos && angle >= displayPos.x0 && angle <= displayPos.x1) {
                return parent;
            }
        }
        
        return null;
    }

    /**
     * Find parent arc under touch position (for swipe scrolling)
     */
    function findParentArcUnderTouch(touchEvent) {
        return findParentArcUnderMouse(touchEvent);  // Same logic, reuse
    }

    /**
     * Find any node (not just parent) under touch position (for tap to zoom)
     */
    function findNodeUnderTouch(touchEvent) {
        const svgNode = svg.node();
        const rect = svgNode.getBoundingClientRect();
        const touchX = touchEvent.clientX - rect.left - rect.width / 2;
        const touchY = touchEvent.clientY - rect.top - rect.height / 2;
        
        const scaleFactor = CONFIG.width / rect.width;
        const scaledX = touchX * scaleFactor;
        const scaledY = touchY * scaleFactor;
        
        const distance = Math.sqrt(scaledX * scaledX + scaledY * scaledY);
        let angle = Math.atan2(scaledY, scaledX) + Math.PI / 2;
        if (angle < 0) angle += 2 * Math.PI;
        
        const focusDepth = currentFocus.depth;
        const relativeDepth = Math.floor(distance / radius);
        
        // Check if inside center (zoom out area)
        if (relativeDepth < 1) return null;
        if (relativeDepth > CONFIG.VISIBLE_DEPTH_RANGE) return null;
        
        const targetDepth = focusDepth + relativeDepth;
        
        // Find all visible nodes at this depth
        const visibleNodes = getVisibleNodes();
        
        for (const node of visibleNodes) {
            if (node.depth !== targetDepth) continue;
            
            const displayPos = getDisplayPosition(node);
            if (!displayPos) continue;
            
            // Check angular position
            if (angle >= displayPos.x0 && angle <= displayPos.x1) {
                // Check radial position
                const innerR = displayPos.y0 * radius;
                const outerR = displayPos.y1 * radius;
                if (distance >= innerR && distance <= outerR) {
                    return node;
                }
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
        // Check cache first
        const cached = displayPositionCache.get(node._id);
        if (cached !== undefined) {
            return cached;
        }
        
        let result;
        
        if (node === currentFocus || !node.parent) {
            result = node.current;
        } else {
            const parent = node.parent;
            const visibleSiblings = getVisibleChildren(parent);
            const siblingIndex = visibleSiblings.indexOf(node);
            
            if (siblingIndex === -1) {
                result = null;
            } else {
                const parentPos = getDisplayPosition(parent);
                if (!parentPos) {
                    result = null;
                } else {
                    const parentSpan = parentPos.x1 - parentPos.x0;
                    const childSpan = parentSpan / visibleSiblings.length;
                    
                    result = {
                        x0: parentPos.x0 + siblingIndex * childSpan,
                        x1: parentPos.x0 + (siblingIndex + 1) * childSpan,
                        y0: node.current.y0,
                        y1: node.current.y1,
                    };
                }
            }
        }
        
        // Cache the result
        displayPositionCache.set(node._id, result);
        return result;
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

    function renderVisible(skipTransition = false) {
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

        // Instant removal for snappy clicks (removed 150ms fade delay)
        paths.exit().remove();

        const entering = paths.enter()
            .append("path")
            .attr("fill", d => d._color)
            .attr("fill-opacity", 0)
            .style("cursor", d => d.children ? "pointer" : "default")
            .style("transition", "filter 0.15s ease")
            .on("click", async (event, d) => {
                // If node has children, just zoom
                if (d.children) {
                    zoomTo(d);
                    return;
                }
                
                // If node is expandable (has children we haven't loaded yet)
                if (d.data._expandable) {
                    // Show loading indicator
                    const target = d3.select(event.target);
                    target.style("opacity", 0.5).style("cursor", "wait");
                    
                    const expanded = await expandNode(d);
                    
                    // Remove loading indicator
                    target.style("opacity", 1).style("cursor", "pointer");
                    
                    if (expanded) {
                        // Re-render all arcs with new layout positions
                        renderVisible();
                        // Zoom into the expanded node
                        zoomTo(d);
                    }
                    return;
                }
                
                // Leaf node - show entity panel (fetch articles)
                if (d.data.entities && d.data.entities.length > 0) {
                    showEntityPanel(d);
                } else {
                    // Try to fetch articles dynamically
                    const articles = await fetchCategoryArticles(d.data.name);
                    if (articles && articles.articles.length > 0) {
                        d.data.entities = articles.articles.map(a => ({
                            name: a.name,
                            views: 0  // Could fetch pageviews separately
                        }));
                        showEntityPanel(d);
                    }
                }
            })
            .on("mouseenter", function(event, d) {
                hoveredNode = d;
                d3.select(this)
                    .attr("fill", d._hoverColor);
                    // .attr("filter", "url(#glow)"); // Removed for performance
                updateInfoPanel(d);
            })
            .on("mouseleave", function(event, d) {
                hoveredNode = null;
                d3.select(this)
                    .attr("fill", d._color);
                    // .attr("filter", null);
                updateInfoPanel(null);
            });

        const updateSelection = entering.merge(paths)
            .attr("d", arc);

        if (skipTransition) {
            updateSelection
                .attr("fill-opacity", d => d.children ? 0.7 : 0.5);
        } else {
            updateSelection
                .transition()
                .duration(150)
                .attr("fill-opacity", d => d.children ? 0.7 : 0.5);
        }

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
            .attr("stroke-width", 2);
            // .attr("filter", "url(#scroll-glow)"); // Removed for performance
        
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
        clearDisplayCache();  // Invalidate cache on zoom
        
        // OPTIMIZED: Only calculate targets for descendants of target (not all 13K nodes)
        const maxRelativeDepth = CONFIG.VISIBLE_DEPTH_RANGE + 2;
        const targetDescendants = descendantsOf(target, maxRelativeDepth);
        
        // Also need to update ancestors for proper transitions
        let ancestor = target.parent;
        while (ancestor) {
            targetDescendants.push(ancestor);
            ancestor = ancestor.parent;
        }
        
        for (const d of targetDescendants) {
            d.target = {
                x0: Math.max(0, Math.min(1, (d.x0 - target.x0) / (target.x1 - target.x0))) * 2 * Math.PI,
                x1: Math.max(0, Math.min(1, (d.x1 - target.x0) / (target.x1 - target.x0))) * 2 * Math.PI,
                y0: Math.max(0, d.y0 - target.depth),
                y1: Math.max(0, d.y1 - target.depth)
            };
        }

        parentScrollOffsets.clear();

        const t = svg.transition().duration(CONFIG.ANIMATION_DURATION);

        t.on("end", () => {
            // OPTIMIZED: Only update current for processed nodes
            for (const d of targetDescendants) {
                if (d.target) {
                    d.current = d.target;
                }
            }
            clearDisplayCache();  // Clear again after transition completes
            renderVisible();
        });

        // OPTIMIZED: Batch DOM updates in next frame
        requestAnimationFrame(() => {
            updateBreadcrumb(target);
            updateScrollHint();
        });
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
            hintEl.innerHTML = 'Hover to see details<br><small style="opacity:0.7">⚡ Scroll on arcs to browse more | 📄 Click leaf categories for articles</small>';
        }
    }

    // ========== Entity Panel Functions with Filtering ==========
    
    const entityPanel = document.getElementById('entity-panel');
    const entityOverlay = document.getElementById('entity-overlay');
    const entityPanelTitle = document.getElementById('entity-panel-title');
    const entityPanelCount = document.getElementById('entity-panel-count');
    const entityList = document.getElementById('entity-list');
    const closeEntityBtn = document.getElementById('close-entity-panel');
    const loadMoreBtn = document.getElementById('load-more-entities');
    
    // Filter controls
    const filterMinViews = document.getElementById('filter-min-views');
    const filterMinViewsLabel = document.getElementById('filter-min-views-label');
    const filterSort = document.getElementById('filter-sort');
    const filterLimit = document.getElementById('filter-limit');
    const visibleCountEl = document.getElementById('visible-count');
    const totalCountEl = document.getElementById('total-count');
    
    // Mode toggle buttons
    const modeFilteredBtn = document.getElementById('mode-filtered');
    const modeRawBtn = document.getElementById('mode-raw');
    
    let currentEntityNode = null;
    let allEntities = [];  // Current entities to display (either filtered or raw)
    let filteredEntities = [];  // After applying frontend filters
    let filterMode = 'filtered';  // 'filtered' or 'raw'
    
    // View thresholds for the slider (exponential scale)
    const VIEW_THRESHOLDS = [0, 1000, 10000, 100000, 500000, 1000000, 10000000];
    const VIEW_LABELS = ['0', '1K', '10K', '100K', '500K', '1M', '10M'];

    /**
     * Format large numbers with K/M suffix
     */
    function formatViews(num) {
        if (num >= 1000000) {
            return (num / 1000000).toFixed(1) + 'M';
        } else if (num >= 1000) {
            return (num / 1000).toFixed(1) + 'K';
        }
        return num.toLocaleString();
    }

    /**
     * Get rank badge class based on position
     */
    function getRankClass(rank) {
        if (rank === 1) return 'gold';
        if (rank === 2) return 'silver';
        if (rank === 3) return 'bronze';
        return '';
    }

    /**
     * Create entity card HTML
     */
    function createEntityCard(entity, displayRank) {
        const wikiUrl = `https://en.wikipedia.org/wiki/${encodeURIComponent(entity.title.replace(/ /g, '_'))}`;
        const rankClass = getRankClass(displayRank);
        
        const card = document.createElement('a');
        card.className = 'entity-card';
        card.href = wikiUrl;
        card.target = '_blank';
        card.rel = 'noopener noreferrer';
        
        card.innerHTML = `
            <div class="entity-rank ${rankClass}">${displayRank}</div>
            <div class="entity-info">
                <div class="entity-title">${escapeHtml(entity.title)}</div>
                <div class="entity-views">${formatViews(entity.views)} views</div>
            </div>
            <span class="entity-link-icon">↗</span>
        `;
        
        return card;
    }

    /**
     * Escape HTML to prevent XSS
     */
    function escapeHtml(text) {
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    /**
     * Apply filters and sorting to entities
     */
    function applyFilters() {
        if (!allEntities.length) return [];
        
        // Get filter values
        const minViewsIdx = filterMinViews ? parseInt(filterMinViews.value, 10) : 0;
        const minViews = VIEW_THRESHOLDS[minViewsIdx] || 0;
        const sortBy = filterSort ? filterSort.value : 'views-desc';
        const limit = filterLimit ? parseInt(filterLimit.value, 10) : 50;
        
        // Update label
        if (filterMinViewsLabel) {
            filterMinViewsLabel.textContent = VIEW_LABELS[minViewsIdx] || '0';
        }
        
        // Filter by min views
        let result = allEntities.filter(e => e.views >= minViews);
        
        // Sort
        switch (sortBy) {
            case 'views-desc':
                result.sort((a, b) => b.views - a.views);
                break;
            case 'views-asc':
                result.sort((a, b) => a.views - b.views);
                break;
            case 'name-asc':
                result.sort((a, b) => a.title.localeCompare(b.title));
                break;
            case 'name-desc':
                result.sort((a, b) => b.title.localeCompare(a.title));
                break;
        }
        
        // Apply limit (100 means show all)
        if (limit < 100) {
            result = result.slice(0, limit);
        }
        
        return result;
    }

    /**
     * Render filtered entities to the list
     */
    function renderFilteredEntities() {
        if (!entityList) return;
        
        filteredEntities = applyFilters();
        entityList.innerHTML = '';
        
        // Update stats
        if (visibleCountEl) visibleCountEl.textContent = filteredEntities.length;
        if (totalCountEl) totalCountEl.textContent = allEntities.length;
        
        // Render cards with new ranking
        filteredEntities.forEach((entity, index) => {
            const card = createEntityCard(entity, index + 1);
            entityList.appendChild(card);
        });
        
        // Hide load more button (we show all filtered at once)
        if (loadMoreBtn) {
            loadMoreBtn.style.display = 'none';
        }
    }

    /**
     * Load entities based on current filter mode
     */
    function loadEntitiesForMode() {
        if (!currentEntityNode) return;
        
        const data = currentEntityNode.data;
        
        // Check if both filtered and raw data are available
        if (filterMode === 'raw' && data.entities_raw) {
            allEntities = [...data.entities_raw];
        } else {
            // Default to filtered entities or fall back to entities
            allEntities = [...(data.entities || [])];
        }
        
        // Update button states
        if (modeFilteredBtn) modeFilteredBtn.classList.toggle('active', filterMode === 'filtered');
        if (modeRawBtn) modeRawBtn.classList.toggle('active', filterMode === 'raw');
        
        // Show indicator if raw mode but no raw data
        if (filterMode === 'raw' && !data.entities_raw) {
            if (entityPanelCount) {
                entityPanelCount.textContent += ' (raw data not available)';
            }
        }
        
        renderFilteredEntities();
    }

    /**
     * Show entity panel for a node
     */
    function showEntityPanel(node) {
        if (!entityPanel || !node.data.entities) return;
        
        currentEntityNode = node;
        filterMode = 'filtered';  // Reset to filtered mode
        
        // Load appropriate entities
        loadEntitiesForMode();
        
        // Update header
        if (entityPanelTitle) {
            entityPanelTitle.textContent = node.data.name;
        }
        if (entityPanelCount) {
            const count = node.data.entity_count || node.data.entities.length;
            const rawCount = node.data.entities_raw ? ` / ${node.data.entities_raw.length} raw` : '';
            entityPanelCount.textContent = `${count} filtered${rawCount} articles`;
        }
        
        // Reset filters to defaults
        if (filterMinViews) filterMinViews.value = 0;
        if (filterMinViewsLabel) filterMinViewsLabel.textContent = '0';
        if (filterSort) filterSort.value = 'views-desc';
        if (filterLimit) filterLimit.value = '50';
        
        // Render entities
        renderFilteredEntities();
        
        // Show panel with animation
        entityPanel.classList.add('open');
        if (entityOverlay) {
            entityOverlay.classList.add('visible');
        }
    }

    /**
     * Hide entity panel
     */
    function hideEntityPanel() {
        if (entityPanel) {
            entityPanel.classList.remove('open');
        }
        if (entityOverlay) {
            entityOverlay.classList.remove('visible');
        }
        currentEntityNode = null;
        allEntities = [];
        filteredEntities = [];
    }

    // Event listeners for entity panel
    if (closeEntityBtn) {
        closeEntityBtn.addEventListener('click', hideEntityPanel);
    }
    if (entityOverlay) {
        entityOverlay.addEventListener('click', hideEntityPanel);
    }
    if (loadMoreBtn) {
        loadMoreBtn.addEventListener('click', renderFilteredEntities);
    }
    
    // Filter change handlers
    if (filterMinViews) {
        filterMinViews.addEventListener('input', renderFilteredEntities);
    }
    if (filterSort) {
        filterSort.addEventListener('change', renderFilteredEntities);
    }
    if (filterLimit) {
        filterLimit.addEventListener('change', renderFilteredEntities);
    }
    
    // Mode toggle handlers
    if (modeFilteredBtn) {
        modeFilteredBtn.addEventListener('click', () => {
            filterMode = 'filtered';
            loadEntitiesForMode();
        });
    }
    if (modeRawBtn) {
        modeRawBtn.addEventListener('click', () => {
            filterMode = 'raw';
            loadEntitiesForMode();
        });
    }
    
    // Close on Escape key
    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            hideEntityPanel();
        }
    });

    document.addEventListener('DOMContentLoaded', loadData);
})();
