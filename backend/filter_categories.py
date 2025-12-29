#!/usr/bin/env python3
"""
Wikipedia Category Filter

Filters out administrative/meta categories to create a discovery-friendly
dataset suitable for all ages.
"""

import json
from pathlib import Path

# Patterns to remove (case-insensitive matching)
REMOVE_PATTERNS = [
    # Geographic/Temporal containers
    " by country", " by period", " by year", " by type", " by location",
    " by region", " by continent", " by city", " by dependent territory",
    " by field", " by ethnicity",
    
    # Wikipedia editorial structures
    " stubs", "Lists of ", "Outlines of ", "Glossaries of ",
    "Wikipedia ", "Categories named", "Articles ",
    
    # People containers (too meta)
    " writers", "People in ", "People associated with ",
    "People by ", "Founders of ",
    
    # Not age-appropriate or too negative
    "Pejorative ", " controversies", "Scandals",
    " pornography", "Killing devices",
    
    # Meta/administrative
    "Works about ", " ministries", "Organizations by ",
    "-related lists", " comparisons", "Technical specifications",
    
    # Overly specific organizational
    " hazards", " waste", " debris",
]

# Exact names to remove
REMOVE_EXACT = {
    "Reference_works",  # Meta category
}


def should_keep(name: str) -> bool:
    """Check if a category name should be kept."""
    if name in REMOVE_EXACT:
        return False
    
    name_lower = name.lower()
    for pattern in REMOVE_PATTERNS:
        if pattern.lower() in name_lower:
            return False
    
    return True


def filter_tree(node: dict) -> dict | None:
    """
    Recursively filter a category tree.
    Returns None if the node should be removed.
    """
    # Check if this node should be kept
    if not should_keep(node.get("name", "")):
        return None
    
    # Create filtered copy
    filtered = {
        "name": node["name"],
        "value": node.get("value", 1),
    }
    
    # Copy expandable flag if present
    if node.get("_expandable"):
        filtered["_expandable"] = True
    
    # Recursively filter children
    if "children" in node:
        filtered_children = []
        for child in node["children"]:
            filtered_child = filter_tree(child)
            if filtered_child is not None:
                filtered_children.append(filtered_child)
        
        if filtered_children:
            filtered["children"] = filtered_children
            filtered["entity_count"] = len(filtered_children)
    
    return filtered


def main():
    input_file = Path(__file__).parent / "sunburst_dataNOTOP20.json"
    output_file = Path(__file__).parent / "sunburst_data_filtered.json"
    
    print("🧹 Wikipedia Category Filter")
    print("=" * 50)
    
    # Load data
    data = json.loads(input_file.read_text())
    
    # Count original
    def count_nodes(node):
        total = 1
        for child in node.get("children", []):
            total += count_nodes(child)
        return total
    
    original_count = count_nodes(data)
    print(f"📥 Loaded {original_count} categories from {input_file.name}")
    
    # Filter
    filtered_data = filter_tree(data)
    
    # Count filtered
    filtered_count = count_nodes(filtered_data)
    removed = original_count - filtered_count
    
    print(f"🗑️  Removed {removed} categories ({removed/original_count*100:.1f}%)")
    print(f"✅ Kept {filtered_count} categories")
    
    # Save
    output_file.write_text(json.dumps(filtered_data, indent=2))
    print(f"\n📄 Saved to {output_file.name}")
    
    # Show sample of what's in Technology now
    print("\n" + "=" * 50)
    print("Sample: Technology subcategories after filtering:\n")
    for child in filtered_data.get("children", []):
        if child["name"] == "Technology":
            for i, sub in enumerate(child.get("children", [])[:20]):
                print(f"  {i+1}. {sub['name']}")
            if len(child.get("children", [])) > 20:
                print(f"  ... and {len(child['children']) - 20} more")
            break


if __name__ == "__main__":
    main()
