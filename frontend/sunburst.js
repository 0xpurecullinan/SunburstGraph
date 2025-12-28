/**
 * Scrollable Sunburst Visualization
 * Based on Observable's Zoomable Sunburst with rank window navigation
 * 
 * Features:
 * - Click to zoom into categories
 * - Shift+Scroll to paginate through ranked entities
 * - Shows rank window indicator (e.g., "Showing ranks 1-10")
 */

(function() {
    'use strict';

    const CONFIG = {
        dataUrl: '../backend/sunburst_data.json',
        width: 928,
        rankWindowSize: 10,
    };

    // State
    let fullData = null;
    let currentRankOffset = 0;
    let maxEntityCount = 0;
    let exploredNodes = new Set();  // Track explored categories
    let allNodes = [];  // Flattened list of all nodes for random selection
    let currentRoot = null;  // Current D3 hierarchy root

    const chartContainer = document.getElementById('sunburst-chart');
    const loadingEl = document.getElementById('loading');
    const breadcrumbEl = document.getElementById('breadcrumb');

    // Create rank indicator element
    const rankIndicator = document.createElement('div');
    rankIndicator.id = 'rank-indicator';
    rankIndicator.style.cssText = `
        position: fixed;
        bottom: 20px;
        left: 50%;
        transform: translateX(-50%);
        background: rgba(0,0,0,0.8);
        color: #fff;
        padding: 10px 20px;
        border-radius: 20px;
        font-size: 14px;
        z-index: 1000;
        display: none;
        backdrop-filter: blur(10px);
    `;
    document.body.appendChild(rankIndicator);

    async function loadData() {
        try {
            const response = await fetch(CONFIG.dataUrl);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            fullData = await response.json();
            maxEntityCount = countMaxEntities(fullData);  // Calculate bounds
            buildChart(filterByRank(fullData, currentRankOffset, CONFIG.rankWindowSize));
            updateRankIndicator();
        } catch (error) {
            console.error('Error loading data:', error);
            loadingEl.innerHTML = `
                <p style="color: var(--text-secondary);">
                    ⚠️ Failed to load data.<br>
                    <small>Run: <code style="color: var(--accent-primary);">python backend/wikidata_fetcher.py</code></small>
                </p>
            `;
        }
    }

    /**
     * Count maximum entities in any leaf category
     */
    function countMaxEntities(node) {
        if (!node.children || node.children.length === 0) return 0;
        
        const hasEntityChildren = node.children.some(c => c.real_value !== undefined);
        if (hasEntityChildren) {
            return node.children.length;
        }
        
        // Recurse and find max across all categories
        return Math.max(...node.children.map(c => countMaxEntities(c)));
    }

    /**
     * Filter entities to show only a specific rank window
     */
    function filterByRank(node, offset, limit) {
        const filtered = { name: node.name };
        
        if (node.children && node.children.length > 0) {
            const hasEntityChildren = node.children.some(c => c.real_value !== undefined);
            
            if (hasEntityChildren) {
                const sorted = [...node.children].sort((a, b) => (b.real_value || 0) - (a.real_value || 0));
                filtered.children = sorted.slice(offset, offset + limit);
            } else {
                filtered.children = node.children.map(c => filterByRank(c, offset, limit));
            }
        } else if (node.value !== undefined) {
            filtered.value = node.value;
        }
        
        return filtered;
    }

    function updateRankIndicator() {
        const start = currentRankOffset + 1;
        const end = Math.min(currentRankOffset + CONFIG.rankWindowSize, maxEntityCount);
        const atStart = currentRankOffset === 0;
        const atEnd = currentRankOffset + CONFIG.rankWindowSize >= maxEntityCount;
        
        let statusText = `📊 Ranks ${start}-${end} of ${maxEntityCount}`;
        if (maxEntityCount <= CONFIG.rankWindowSize) {
            statusText = `📊 Showing all ${maxEntityCount} entities`;
        } else {
            statusText += atStart ? ' (at start)' : atEnd ? ' (at end)' : ' | Shift+Scroll';
        }
        
        rankIndicator.textContent = statusText;
        rankIndicator.style.display = 'block';
    }

    function buildChart(data) {
        // Clear previous chart
        chartContainer.innerHTML = '';
        loadingEl.classList.add('hidden');

        const width = CONFIG.width;
        const height = width;
        const radius = width / 6;

        // Color scale based on top-level categories
        const color = d3.scaleOrdinal(d3.quantize(d3.interpolateRainbow, data.children?.length + 1 || 2));

        // Compute the layout
        const hierarchy = d3.hierarchy(data)
            .sum(d => d.value || 0)
            .sort((a, b) => (b.value || 0) - (a.value || 0));
        
        const root = d3.partition()
            .size([2 * Math.PI, hierarchy.height + 1])
            (hierarchy);
        
        root.each(d => d.current = d);
        
        // Store for random discovery
        currentRoot = root;
        allNodes = root.descendants();

        // Arc generator
        const arc = d3.arc()
            .startAngle(d => d.x0)
            .endAngle(d => d.x1)
            .padAngle(d => Math.min((d.x1 - d.x0) / 2, 0.005))
            .padRadius(radius * 1.5)
            .innerRadius(d => d.y0 * radius)
            .outerRadius(d => Math.max(d.y0 * radius, d.y1 * radius - 1));

        // Create SVG
        const svg = d3.select(chartContainer)
            .append("svg")
            .attr("viewBox", [-width / 2, -height / 2, width, width])
            .style("font", "10px sans-serif")
            .style("max-width", "100%")
            .style("height", "auto");

        // Append arcs
        const path = svg.append("g")
            .selectAll("path")
            .data(root.descendants().slice(1))
            .join("path")
            .attr("fill", d => { 
                let node = d;
                while (node.depth > 1) node = node.parent; 
                return color(node.data.name); 
            })
            .attr("fill-opacity", d => arcVisible(d.current) ? (d.children ? 0.6 : 0.4) : 0)
            .attr("pointer-events", d => arcVisible(d.current) ? "auto" : "none")
            .attr("d", d => arc(d.current));

        // Make clickable if has children
        path.filter(d => d.children)
            .style("cursor", "pointer")
            .on("click", clicked);

        // Hover handler to update info panel
        path.on("mouseover", (event, d) => {
            updateInfoPanel(d);
        }).on("mouseout", () => {
            clearInfoPanel();
        });

        function updateInfoPanel(d) {
            const format = d3.format(",d");
            const data = d.data;
            
            document.getElementById('stat-name').textContent = data.name || '—';
            
            // Determine type based on depth
            const types = ['Root', 'Industry', 'Subcategory', 'Entity'];
            document.getElementById('stat-type').textContent = types[d.depth] || 'Unknown';
            
            // Entity count (for categories)
            if (data.entity_count !== undefined) {
                document.getElementById('stat-count').textContent = format(data.entity_count);
            } else if (d.children) {
                document.getElementById('stat-count').textContent = d.children.length + ' (visible)';
            } else {
                document.getElementById('stat-count').textContent = '—';
            }
            
            // Popularity (for entities)
            document.getElementById('stat-links').textContent = 
                data.real_value !== undefined ? format(data.real_value) : '—';
            
            // Arc size value
            document.getElementById('stat-score').textContent = 
                data.value !== undefined ? data.value : '—';
            
            // Depth
            document.getElementById('stat-depth').textContent = d.depth;
            
            // Scrollable?
            const isScrollable = data.entity_count && data.entity_count > CONFIG.rankWindowSize;
            document.getElementById('stat-scroll').textContent = 
                isScrollable ? `✅ Yes (${data.entity_count} > ${CONFIG.rankWindowSize})` : '—';
        }

        function clearInfoPanel() {
            document.getElementById('stat-name').textContent = '—';
            document.getElementById('stat-type').textContent = '—';
            document.getElementById('stat-count').textContent = '—';
            document.getElementById('stat-links').textContent = '—';
            document.getElementById('stat-score').textContent = '—';
            document.getElementById('stat-depth').textContent = '—';
            document.getElementById('stat-scroll').textContent = '—';
        }

        // Tooltips with entity count and scroll info
        const format = d3.format(",d");
        path.append("title")
            .text(d => {
                const ancestors = d.ancestors().map(d => d.data.name).reverse().join(" › ");
                const parts = [ancestors];
                
                // Entity: show popularity
                if (d.data.real_value !== undefined) {
                    parts.push(`Popularity: ${format(d.data.real_value)} sitelinks`);
                }
                
                // Category: show entity count and scroll info
                if (d.data.entity_count !== undefined) {
                    const count = d.data.entity_count;
                    parts.push(`📊 ${count} entities`);
                    if (count > CONFIG.rankWindowSize) {
                        parts.push(`⤵ Scrollable (Shift+Scroll to see more)`);
                    }
                }
                
                return parts.join('\n');
            });

        // Labels
        const label = svg.append("g")
            .attr("pointer-events", "none")
            .attr("text-anchor", "middle")
            .style("user-select", "none")
            .selectAll("text")
            .data(root.descendants().slice(1))
            .join("text")
            .attr("dy", "0.35em")
            .attr("fill-opacity", d => +labelVisible(d.current))
            .attr("transform", d => labelTransform(d.current))
            .text(d => d.data.name);

        // Center circle for zoom-out
        const parent = svg.append("circle")
            .datum(root)
            .attr("r", radius)
            .attr("fill", "none")
            .attr("pointer-events", "all")
            .style("cursor", "pointer")
            .on("click", clicked);

        // Center text
        svg.append("text")
            .attr("text-anchor", "middle")
            .attr("dy", "0.35em")
            .attr("fill", "var(--text-secondary)")
            .attr("font-size", "12px")
            .attr("pointer-events", "none")
            .text("Click center to zoom out");

        // Initial breadcrumb
        updateBreadcrumb(root);

        // Scroll handler for rank navigation (with bounds checking)
        svg.on("wheel", (event) => {
            if (event.shiftKey && maxEntityCount > CONFIG.rankWindowSize) {
                event.preventDefault();
                const delta = event.deltaY > 0 ? CONFIG.rankWindowSize : -CONFIG.rankWindowSize;
                const newOffset = currentRankOffset + delta;
                
                // Bounds check: don't scroll past data limits
                const maxOffset = Math.max(0, maxEntityCount - CONFIG.rankWindowSize);
                currentRankOffset = Math.max(0, Math.min(maxOffset, newOffset));
                
                // Rebuild chart with new rank window
                buildChart(filterByRank(fullData, currentRankOffset, CONFIG.rankWindowSize));
                updateRankIndicator();
            }
        });

        // Click handler for zoom
        function clicked(event, p) {
            parent.datum(p.parent || root);

            root.each(d => d.target = {
                x0: Math.max(0, Math.min(1, (d.x0 - p.x0) / (p.x1 - p.x0))) * 2 * Math.PI,
                x1: Math.max(0, Math.min(1, (d.x1 - p.x0) / (p.x1 - p.x0))) * 2 * Math.PI,
                y0: Math.max(0, d.y0 - p.depth),
                y1: Math.max(0, d.y1 - p.depth)
            });

            const t = svg.transition().duration(event && event.altKey ? 7500 : 750);

            path.transition(t)
                .tween("data", d => {
                    const i = d3.interpolate(d.current, d.target);
                    return t => d.current = i(t);
                })
                .filter(function(d) {
                    return +this.getAttribute("fill-opacity") || arcVisible(d.target);
                })
                .attr("fill-opacity", d => arcVisible(d.target) ? (d.children ? 0.6 : 0.4) : 0)
                .attr("pointer-events", d => arcVisible(d.target) ? "auto" : "none")
                .attrTween("d", d => () => arc(d.current));

            label.filter(function(d) {
                return +this.getAttribute("fill-opacity") || labelVisible(d.target);
            }).transition(t)
                .attr("fill-opacity", d => +labelVisible(d.target))
                .attrTween("transform", d => () => labelTransform(d.current));

            updateBreadcrumb(p);
        }

        function arcVisible(d) {
            return d.y1 <= 3 && d.y0 >= 1 && d.x1 > d.x0;
        }

        function labelVisible(d) {
            return d.y1 <= 3 && d.y0 >= 1 && (d.y1 - d.y0) * (d.x1 - d.x0) > 0.03;
        }

        function labelTransform(d) {
            const x = (d.x0 + d.x1) / 2 * 180 / Math.PI;
            const y = (d.y0 + d.y1) / 2 * radius;
            return `rotate(${x - 90}) translate(${y},0) rotate(${x < 180 ? 0 : 180})`;
        }

        function updateBreadcrumb(node) {
            const ancestors = node.ancestors().reverse();
            breadcrumbEl.innerHTML = '';
            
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
                item.addEventListener('click', () => clicked(null, n));
                breadcrumbEl.appendChild(item);
            });
        }
    }

    // Keyboard shortcuts
    document.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
            currentRankOffset += CONFIG.rankWindowSize;
            buildChart(filterByRank(fullData, currentRankOffset, CONFIG.rankWindowSize));
            updateRankIndicator();
        } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
            currentRankOffset = Math.max(0, currentRankOffset - CONFIG.rankWindowSize);
            buildChart(filterByRank(fullData, currentRankOffset, CONFIG.rankWindowSize));
            updateRankIndicator();
        } else if (e.key === 'Home') {
            currentRankOffset = 0;
            buildChart(filterByRank(fullData, currentRankOffset, CONFIG.rankWindowSize));
            updateRankIndicator();
        }
    });

    // Random Discovery - jump to an unexplored category
    function randomDiscovery() {
        if (!currentRoot || allNodes.length === 0) return;
        
        // Filter to unexplored nodes with children (categories, not leaves)
        const unexplored = allNodes.filter(n => 
            !exploredNodes.has(n.data.name) && 
            n.children && 
            n.children.length > 0
        );
        
        if (unexplored.length === 0) {
            alert('🎉 You have explored all categories!');
            return;
        }
        
        // Pick a random unexplored node
        const randomNode = unexplored[Math.floor(Math.random() * unexplored.length)];
        
        // Simulate a click on it
        const event = new MouseEvent('click');
        randomNode.element?.dispatchEvent(event);
        
        // Mark as explored
        exploredNodes.add(randomNode.data.name);
        updateExplorationStats();
    }
    
    function updateExplorationStats() {
        const statsEl = document.getElementById('exploration-stats');
        if (statsEl) {
            statsEl.textContent = `Explored: ${exploredNodes.size} categories`;
        }
    }
    
    // Connect Random Discovery button
    document.addEventListener('DOMContentLoaded', () => {
        loadData();
        
        const randomBtn = document.getElementById('random-jump');
        if (randomBtn) {
            randomBtn.addEventListener('click', randomDiscovery);
        }
    });
})();
