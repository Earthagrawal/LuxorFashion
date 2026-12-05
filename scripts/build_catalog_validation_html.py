import json
import os

def generate_catalog_validation_html():
    json_path = "Data Preparation/final_article_hierarchy.json"
    with open(json_path, "r", encoding="utf-8") as f:
        articles = json.load(f)

    # Group by category for statistics
    cat_counts = {}
    for a in articles:
        cat = a.get("category", "Uncategorized")
        cat_counts[cat] = cat_counts.get(cat, 0) + 1

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Luxury Catalog Hierarchy & Mapping Validator</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet">
    <style>
        :root {{
            --bg-main: #090a0f;
            --bg-card: #12141c;
            --bg-card-hover: #181b26;
            --border: #232738;
            --border-hover: #3b4260;
            --text-primary: #f1f5f9;
            --text-secondary: #94a3b8;
            --text-muted: #64748b;
            --accent-gold: #eab308;
            --accent-blue: #38bdf8;
            --accent-purple: #a855f7;
            --accent-green: #22c55e;
            --accent-red: #ef4444;
            --badge-bg: #1e2230;
        }}

        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}

        body {{
            font-family: "Plus Jakarta Sans", -apple-system, BlinkMacSystemFont, sans-serif;
            background-color: var(--bg-main);
            color: var(--text-primary);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
        }}

        /* Top Header */
        header {{
            background: rgba(18, 20, 28, 0.85);
            backdrop-filter: blur(16px);
            border-bottom: 1px solid var(--border);
            padding: 16px 28px;
            position: sticky;
            top: 0;
            z-index: 100;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 20px;
        }}

        .brand {{
            display: flex;
            align-items: center;
            gap: 12px;
        }}

        .brand-logo {{
            width: 38px;
            height: 38px;
            border-radius: 10px;
            background: linear-gradient(135deg, #eab308 0%, #ca8a04 100%);
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 18px;
            color: #000;
            box-shadow: 0 0 20px rgba(234, 179, 8, 0.3);
        }}

        .brand-text h1 {{
            font-size: 17px;
            font-weight: 700;
            letter-spacing: -0.3px;
        }}

        .brand-text p {{
            font-size: 12px;
            color: var(--text-muted);
        }}

        .header-stats {{
            display: flex;
            align-items: center;
            gap: 16px;
        }}

        .stat-pill {{
            background: var(--badge-bg);
            border: 1px solid var(--border);
            padding: 6px 14px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: 600;
            color: var(--text-secondary);
        }}

        .stat-pill b {{
            color: var(--accent-gold);
            font-size: 13px;
        }}

        .search-box {{
            position: relative;
            width: 320px;
        }}

        .search-box input {{
            width: 100%;
            padding: 9px 14px 9px 38px;
            background: #0f1118;
            border: 1px solid var(--border);
            border-radius: 8px;
            color: #fff;
            font-size: 13px;
            font-family: inherit;
            outline: none;
            transition: all 0.2s ease;
        }}

        .search-box input:focus {{
            border-color: var(--accent-blue);
            box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.15);
        }}

        .search-box svg {{
            position: absolute;
            left: 12px;
            top: 50%;
            transform: translateY(-50%);
            width: 16px;
            height: 16px;
            fill: var(--text-muted);
        }}

        /* Layout */
        .app-container {{
            display: flex;
            flex: 1;
            overflow: hidden;
        }}

        /* Sidebar Navigation */
        aside {{
            width: 280px;
            background: #0d0f15;
            border-right: 1px solid var(--border);
            padding: 20px 14px;
            display: flex;
            flex-direction: column;
            gap: 6px;
            overflow-y: auto;
            max-height: calc(100vh - 71px);
            position: sticky;
            top: 71px;
        }}

        .nav-header {{
            font-size: 11px;
            font-weight: 700;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.8px;
            padding: 8px 10px 4px 10px;
        }}

        .nav-item {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 10px 12px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 13px;
            font-weight: 500;
            color: var(--text-secondary);
            transition: all 0.15s ease;
            border: 1px solid transparent;
        }}

        .nav-item:hover {{
            background: #141722;
            color: var(--text-primary);
        }}

        .nav-item.active {{
            background: linear-gradient(90deg, rgba(234, 179, 8, 0.12) 0%, rgba(234, 179, 8, 0.03) 100%);
            border-color: rgba(234, 179, 8, 0.35);
            color: #fbbf24;
            font-weight: 700;
        }}

        .nav-count {{
            font-size: 11px;
            font-weight: 700;
            padding: 2px 7px;
            border-radius: 10px;
            background: #1e2230;
            color: var(--text-muted);
        }}

        .nav-item.active .nav-count {{
            background: rgba(234, 179, 8, 0.25);
            color: #fef08a;
        }}

        /* Main Content View */
        main {{
            flex: 1;
            padding: 24px 32px 60px 32px;
            overflow-y: auto;
        }}

        .view-header {{
            margin-bottom: 20px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 16px;
        }}

        .view-title-group h2 {{
            font-size: 22px;
            font-weight: 700;
            letter-spacing: -0.4px;
        }}

        .view-title-group p {{
            font-size: 13px;
            color: var(--text-muted);
            margin-top: 2px;
        }}

        /* Subcategory Filter Chips */
        .chip-container {{
            display: flex;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
            margin-bottom: 24px;
            padding-bottom: 16px;
            border-bottom: 1px solid var(--border);
        }}

        .chip {{
            padding: 6px 14px;
            border-radius: 20px;
            background: #141722;
            border: 1px solid var(--border);
            font-size: 12px;
            font-weight: 600;
            color: var(--text-secondary);
            cursor: pointer;
            transition: all 0.15s ease;
        }}

        .chip:hover {{
            border-color: var(--border-hover);
            color: #fff;
        }}

        .chip.active {{
            background: #2563eb;
            border-color: #3b82f6;
            color: #fff;
            box-shadow: 0 0 12px rgba(37, 99, 235, 0.4);
        }}

        /* Product Grid */
        .product-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
            gap: 20px;
        }}

        /* Product Card */
        .card {{
            background: var(--bg-card);
            border: 1px solid var(--border);
            border-radius: 12px;
            overflow: hidden;
            display: flex;
            flex-direction: column;
            transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1);
            position: relative;
        }}

        .card:hover {{
            transform: translateY(-3px);
            border-color: var(--border-hover);
            background: var(--bg-card-hover);
            box-shadow: 0 12px 30px rgba(0, 0, 0, 0.4);
        }}

        .card-img-wrap {{
            height: 220px;
            background: #181b26;
            position: relative;
            display: flex;
            align-items: center;
            justify-content: center;
            overflow: hidden;
            padding: 16px;
            border-bottom: 1px solid var(--border);
        }}

        .card-img-wrap img {{
            max-height: 190px;
            max-width: 100%;
            object-fit: contain;
            transition: transform 0.3s ease;
        }}

        .card:hover .card-img-wrap img {{
            transform: scale(1.04);
        }}

        .sku-badge {{
            position: absolute;
            top: 10px;
            left: 10px;
            background: rgba(10, 11, 16, 0.85);
            border: 1px solid var(--border);
            backdrop-filter: blur(8px);
            padding: 3px 8px;
            border-radius: 6px;
            font-family: "JetBrains Mono", monospace;
            font-size: 11px;
            font-weight: 600;
            color: var(--accent-gold);
        }}

        .price-badge {{
            position: absolute;
            bottom: 10px;
            right: 10px;
            background: rgba(10, 11, 16, 0.9);
            border: 1px solid var(--border);
            backdrop-filter: blur(8px);
            padding: 4px 10px;
            border-radius: 6px;
            font-size: 13px;
            font-weight: 700;
            color: var(--accent-green);
        }}

        .card-body {{
            padding: 16px;
            display: flex;
            flex-direction: column;
            gap: 12px;
            flex: 1;
        }}

        .card-title {{
            font-size: 15px;
            font-weight: 700;
            color: #fff;
            line-height: 1.3;
        }}

        /* Property Table */
        .prop-grid {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 6px 12px;
            background: #0d0f15;
            padding: 10px 12px;
            border-radius: 8px;
            border: 1px solid #1a1d29;
            font-size: 11.5px;
        }}

        .prop-row {{
            display: flex;
            flex-direction: column;
            gap: 1px;
        }}

        .prop-key {{
            color: var(--text-muted);
            font-size: 10px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}

        .prop-val {{
            color: var(--text-secondary);
            font-weight: 600;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}

        .prop-val.highlight {{
            color: var(--accent-blue);
        }}

        .prop-val.color-pill {{
            display: inline-flex;
            align-items: center;
            gap: 5px;
        }}

        .dot {{
            width: 8px;
            height: 8px;
            border-radius: 50%;
            display: inline-block;
        }}

        .desc-box {{
            font-size: 11.5px;
            color: var(--text-muted);
            line-height: 1.45;
            display: -webkit-box;
            -webkit-line-clamp: 2;
            -webkit-box-orient: vertical;
            overflow: hidden;
            margin-top: auto;
            border-top: 1px dashed #1e2230;
            padding-top: 8px;
        }}

        /* Empty State */
        .empty-state {{
            grid-column: 1 / -1;
            text-align: center;
            padding: 60px 20px;
            color: var(--text-muted);
        }}

        .empty-state h3 {{
            font-size: 16px;
            color: var(--text-secondary);
            margin-bottom: 6px;
        }}
    </style>
</head>
<body>

    <header>
        <div class="brand">
            <div class="brand-logo">LV</div>
            <div class="brand-text">
                <h1>Catalog Hierarchy & Mapping Validator</h1>
                <p>Interactive Multi-Page Catalog Inspection</p>
            </div>
        </div>

        <div class="header-stats">
            <div class="stat-pill">Total Active SKUs: <b id="total-sku-count">0</b></div>
            <div class="stat-pill">Categories: <b id="total-cat-count">0</b></div>
            <div class="search-box">
                <svg viewBox="0 0 24 24"><path d="M10 18a7.952 7.952 0 0 0 4.897-1.688l4.396 4.396 1.414-1.414-4.396-4.396A7.952 7.952 0 0 0 18 10c0-4.411-3.589-8-8-8s-8 3.589-8 8 3.589 8 8 8zm0-14c3.309 0 6 2.691 6 6s-2.691 6-6 6-6-2.691-6-6 2.691-6 6-6z"/></svg>
                <input type="text" id="searchInput" placeholder="Search SKU, Name, Color, Material..." oninput="handleSearch()">
            </div>
        </div>
    </header>

    <div class="app-container">
        <!-- Sidebar Navigation -->
        <aside id="categoryNav">
            <div class="nav-header">Product Categories</div>
            <!-- Dynamic Navigation Items -->
        </aside>

        <!-- Main Product Grid -->
        <main>
            <div class="view-header">
                <div class="view-title-group">
                    <h2 id="activeCategoryTitle">Category</h2>
                    <p id="activeCategorySubtitle">Showing items for this category</p>
                </div>
            </div>

            <!-- Subcategory Filter Chips -->
            <div class="chip-container" id="subcategoryChips">
                <!-- Dynamic Chips -->
            </div>

            <!-- Product Grid -->
            <div class="product-grid" id="productGrid">
                <!-- Dynamic Cards -->
            </div>
        </main>
    </div>

    <script>
        const catalogData = {json.dumps(articles)};

        const COLOR_HEX_MAP = {{
            "Black": "#18181b",
            "White": "#f4f4f5",
            "Blue": "#3b82f6",
            "Red": "#ef4444",
            "Brown": "#854d0e",
            "Pink": "#ec4899",
            "Green": "#22c55e",
            "Grey": "#94a3b8",
            "Beige": "#d6c7a1",
            "Gold": "#eab308",
            "Silver": "#cbd5e1",
            "Yellow": "#facc15",
            "Orange": "#f97316",
            "Purple": "#a855f7",
            "Multicolor": "#f43f5e"
        }};

        let currentCategory = "";
        let currentSubcategory = "ALL";
        let searchQuery = "";

        // 1. Group articles by category
        const categoriesMap = {{}};
        catalogData.forEach(item => {{
            const cat = item.category || "Uncategorized";
            if (!categoriesMap[cat]) categoriesMap[cat] = [];
            categoriesMap[cat].push(item);
        }});

        const categoryList = Object.keys(categoriesMap).sort();

        // 2. Initialize App
        function initApp() {{
            document.getElementById("total-sku-count").textContent = catalogData.length;
            document.getElementById("total-cat-count").textContent = categoryList.length;

            renderSidebar();
            if (categoryList.length > 0) {{
                switchCategory(categoryList[0]);
            }}
        }}

        // 3. Render Sidebar Navigation
        function renderSidebar() {{
            const nav = document.getElementById("categoryNav");
            nav.innerHTML = '<div class="nav-header">Product Categories</div>';

            categoryList.forEach(cat => {{
                const count = categoriesMap[cat].length;
                const div = document.createElement("div");
                div.className = `nav-item ${{cat === currentCategory ? "active" : ""}}`;
                div.id = `nav-${{cat.replace(/\\s+/g, "-")}}`;
                div.onclick = () => switchCategory(cat);
                div.innerHTML = `
                    <span>${{cat}}</span>
                    <span class="nav-count">${{count}}</span>
                `;
                nav.appendChild(div);
            }});
        }}

        // 4. Switch Active Category
        function switchCategory(cat) {{
            currentCategory = cat;
            currentSubcategory = "ALL";
            searchQuery = "";
            document.getElementById("searchInput").value = "";

            // Update sidebar active class
            document.querySelectorAll(".nav-item").forEach(el => el.classList.remove("active"));
            const activeNav = document.getElementById(`nav-${{cat.replace(/\\s+/g, "-")}}`);
            if (activeNav) activeNav.classList.add("active");

            // Update headers
            document.getElementById("activeCategoryTitle").textContent = cat;
            const items = categoriesMap[cat] || [];
            document.getElementById("activeCategorySubtitle").textContent = `Showing all ${{items.length}} items with complete grounded properties`;

            renderChips(cat);
            renderProducts();
        }}

        // 5. Render Subcategory Chips
        function renderChips(cat) {{
            const container = document.getElementById("subcategoryChips");
            container.innerHTML = "";

            const items = categoriesMap[cat] || [];
            const subcategories = new Set();
            items.forEach(i => {{
                if (i.subcategory) subcategories.add(i.subcategory);
            }});

            const sortedSubs = Array.from(subcategories).sort();

            // "ALL" chip
            const allChip = document.createElement("div");
            allChip.className = `chip ${{currentSubcategory === "ALL" ? "active" : ""}}`;
            allChip.textContent = `All Subcategories (${{items.length}})`;
            allChip.onclick = () => {{
                currentSubcategory = "ALL";
                renderChips(cat);
                renderProducts();
            }};
            container.appendChild(allChip);

            sortedSubs.forEach(sub => {{
                const subCount = items.filter(i => i.subcategory === sub).length;
                const chip = document.createElement("div");
                chip.className = `chip ${{currentSubcategory === sub ? "active" : ""}}`;
                chip.textContent = `${{sub.replace(cat + " - ", "")}} (${{subCount}})`;
                chip.onclick = () => {{
                    currentSubcategory = sub;
                    renderChips(cat);
                    renderProducts();
                }};
                container.appendChild(chip);
            }});
        }}

        // 6. Handle Search Input
        function handleSearch() {{
            searchQuery = document.getElementById("searchInput").value.trim().toLowerCase();
            renderProducts();
        }}

        // 7. Render Product Grid
        function renderProducts() {{
            const grid = document.getElementById("productGrid");
            grid.innerHTML = "";

            let items = categoriesMap[currentCategory] || [];

            // Filter by subcategory
            if (currentSubcategory !== "ALL") {{
                items = items.filter(i => i.subcategory === currentSubcategory);
            }}

            // Filter by search query
            if (searchQuery) {{
                items = items.filter(i => {{
                    const text = `${{i.id}} ${{i.name}} ${{i.color}} ${{i.material}} ${{i.subcategory}} ${{i.line}} ${{i.type || ""}}`.toLowerCase();
                    return text.includes(searchQuery);
                }});
            }}

            if (items.length === 0) {{
                grid.innerHTML = `
                    <div class="empty-state">
                        <h3>No products found</h3>
                        <p>No products match your active filters or search criteria.</p>
                    </div>
                `;
                return;
            }}

            items.forEach(p => {{
                const card = document.createElement("div");
                card.className = "card";

                const colorDotColor = COLOR_HEX_MAP[p.color] || "#888";
                const imgUrl = p.image_url || "https://via.placeholder.com/300?text=No+Image";
                const priceFormatted = Number(p.price || 0).toLocaleString("en-GB", {{ minimumFractionDigits: 2, maximumFractionDigits: 2 }});
                const typeRow = p.type && p.type !== "NA" ? `
                    <div class="prop-row">
                        <span class="prop-key">Type</span>
                        <span class="prop-val highlight">${{p.type}}</span>
                    </div>
                ` : `
                    <div class="prop-row">
                        <span class="prop-key">Gender</span>
                        <span class="prop-val">${{p.gender || "Unisex"}}</span>
                    </div>
                `;

                card.innerHTML = `
                    <div class="card-img-wrap">
                        <span class="sku-badge">ID: ${{p.id}}</span>
                        <img src="${{imgUrl}}" alt="${{p.name}}" loading="lazy" onerror="this.src='https://via.placeholder.com/300?text=LV+Item'">
                        <span class="price-badge">£${{priceFormatted}} GBP</span>
                    </div>
                    <div class="card-body">
                        <div class="card-title">${{p.name}}</div>

                        <div class="prop-grid">
                            <div class="prop-row">
                                <span class="prop-key">Subcategory</span>
                                <span class="prop-val" title="${{p.subcategory}}">${{p.subcategory ? p.subcategory.replace(p.category + " - ", "") : "NA"}}</span>
                            </div>
                            ${{typeRow}}
                            <div class="prop-row">
                                <span class="prop-key">Color</span>
                                <span class="prop-val color-pill">
                                    <span class="dot" style="background-color: ${{colorDotColor}};"></span>
                                    ${{p.color || "NA"}}
                                </span>
                            </div>
                            <div class="prop-row">
                                <span class="prop-key">Material</span>
                                <span class="prop-val" title="${{p.material}}">${{p.material || "NA"}}</span>
                            </div>
                            <div class="prop-row">
                                <span class="prop-key">Line / Canvas</span>
                                <span class="prop-val">${{p.line || "Core"}}</span>
                            </div>
                            <div class="prop-row">
                                <span class="prop-key">Tier / Season</span>
                                <span class="prop-val">${{p.tier || "Core"}} (${{p.season || "NA"}})</span>
                            </div>
                        </div>

                        <div class="desc-box" title="${{p.description}}">
                            ${{p.description || "No description provided."}}
                        </div>
                    </div>
                `;
                grid.appendChild(card);
            }});
        }}

        // Initialize on load
        window.addEventListener("DOMContentLoaded", initApp);
    </script>
</body>
</html>"""

    with open("catalog_validation.html", "w", encoding="utf-8") as f:
        f.write(html_content)
    print("Catalog validation HTML generated successfully!")

if __name__ == "__main__":
    generate_catalog_validation_html()
