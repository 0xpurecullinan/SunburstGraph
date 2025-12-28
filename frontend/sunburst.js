/**
 * Wikipedia Category Explorer - Sunburst Visualization
 * 
 * A clean D3.js sunburst chart for exploring Wikipedia category hierarchies.
 * Features: Click to zoom, breadcrumb navigation, hover info panel.
 */

(function() {
    'use strict';

    const CONFIG = {
        dataUrl: '../backend/sunburst_data.json',
        width: 928,
    };

    // DOM elements
    const chartContainer = document.getElementById('sunburst-chart');
    const loadingEl = document.getElementById('loading');
    const breadcrumbEl = document.getElementById('breadcrumb');

    // Load and display data
    async function loadData() {
        try {
            const response = await fetch(CONFIG.dataUrl);
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            const data = await response.json();
            buildChart(data);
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

    function buildChart(data) {
        chartContainer.innerHTML = '';
        loadingEl.classList.add('hidden');

        const width = CONFIG.width;
        const height = width;
        const radius = width / 6;

        // Color scale
        const color = d3.scaleOrdinal(d3.quantize(d3.interpolateRainbow, data.children?.length + 1 || 2));

        // Create hierarchy
        const hierarchy = d3.hierarchy(data)
            .sum(d => d.value || 0)
            .sort((a, b) => (b.value || 0) - (a.value || 0));
        
        const root = d3.partition()
            .size([2 * Math.PI, hierarchy.height + 1])
            (hierarchy);
        
        root.each(d => d.current = d);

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

        // Draw arcs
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

        path.filter(d => d.children)
            .style("cursor", "pointer")
            .on("click", clicked);

        // Tooltips
        path.append("title")
            .text(d => {
                const ancestors = d.ancestors().map(d => d.data.name).reverse().join(" › ");
                const parts = [ancestors];
                
                if (d.data.entity_count !== undefined) {
                    parts.push(`📂 ${d.data.entity_count} subcategories`);
                }
                
                if (d.data._expandable) {
                    parts.push(`⤵ More categories available`);
                }
                
                return parts.join('\n');
            });

        // Hover info panel update
        path.on("mouseover", function(event, d) {
            updateInfoPanel(d);
        }).on("mouseout", function() {
            updateInfoPanel(null);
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

        // Center circle (click to zoom out)
        const parent = svg.append("circle")
            .datum(root)
            .attr("r", radius)
            .attr("fill", "none")
            .attr("pointer-events", "all")
            .style("cursor", "pointer")
            .on("click", clicked);

        svg.append("text")
            .attr("text-anchor", "middle")
            .attr("dy", "0.35em")
            .attr("fill", "var(--text-secondary)")
            .attr("font-size", "12px")
            .attr("pointer-events", "none")
            .text("Click center to zoom out");

        updateBreadcrumb(root);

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
    }

    function updateInfoPanel(node) {
        const statName = document.getElementById('stat-name');
        const statType = document.getElementById('stat-type');
        const statCount = document.getElementById('stat-count');
        const statDepth = document.getElementById('stat-depth');

        if (!node) {
            statName.textContent = '—';
            statType.textContent = '—';
            if (statCount) statCount.textContent = '—';
            if (statDepth) statDepth.textContent = '—';
            return;
        }

        statName.textContent = node.data.name;
        statType.textContent = node.children ? 'Category' : 'Leaf';
        
        if (statCount) {
            statCount.textContent = node.data.entity_count || (node.children?.length || 0);
        }
        
        if (statDepth) {
            statDepth.textContent = node.depth;
        }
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
                breadcrumbEl.appendChild(item);
            });
        }
    }

    document.addEventListener('DOMContentLoaded', loadData);
})();
