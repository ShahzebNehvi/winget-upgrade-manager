#!/usr/bin/env python3
"""Compare winget upgrade lists between runs and interactively select packages to upgrade."""

import subprocess
import re
import sys
from pathlib import Path

# File paths
PREV_FILE = Path.home() / ".winget-upgrade-last.txt"
CURR_FILE = Path.home() / ".winget-upgrade-current.txt"

def run_winget():
    """Run winget upgrade and capture output."""
    print("Checking for upgrades...", end="", flush=True)
    try:
        result = subprocess.run(
            ["winget", "upgrade", "--disable-interactivity"],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            check=False
        )
        print(" Done!")
        return result.stdout
    except FileNotFoundError:
        print("\n\033[91mError: winget not found. Make sure Windows Package Manager is installed.\033[0m")
        sys.exit(1)

def extract_packages(output):
    """Extract only package lines from winget output and parse into columns."""
    lines = output.split('\n')
    packages = []
    package_data = []
    in_table = False
    
    for line in lines:
        # Find the table header
        if re.match(r'^Name\s+Id\s+Version', line):
            in_table = True
            continue
        
        # Skip separator line
        if in_table and re.match(r'^-+', line):
            continue
        
        # Stop at footer
        if re.match(r'^\d+\s+upgrades? available', line):
            break
        if re.match(r'^No applicable update', line):
            break
        
        # Extract package lines
        if in_table:
            # Must have Package.ID format and end with source
            if re.search(r'\S+\.\S+', line) and re.search(r'(winget|msstore)\s*$', line):
                # Normalize Unicode characters
                normalized = line
                # Replace various Unicode characters with ASCII equivalents
                replacements = [
                    ('\u2026', '...'),  # Ellipsis
                    ('\u2013', '-'),    # En dash
                    ('\u2014', '-'),    # Em dash
                    ('\u2018', "'"),    # Left single quote
                    ('\u2019', "'"),    # Right single quote
                    ('\u201c', '"'),    # Left double quote
                    ('\u201d', '"'),    # Right double quote
                ]
                for old, new in replacements:
                    normalized = normalized.replace(old, new)
                
                # Remove any remaining non-ASCII characters
                normalized = ''.join(c if ord(c) < 128 else '' for c in normalized)
                normalized = normalized.strip()
                
                if normalized:
                    # Parse the line into columns
                    parts = normalized.split()
                    if len(parts) >= 5:
                        # Extract fields (source is last, versions are last 2 before source)
                        source = parts[-1]
                        available_ver = parts[-2]
                        current_ver = parts[-3]
                        
                        # Package ID - find the one with a dot
                        pkg_id = None
                        for i, part in enumerate(parts[:-3]):
                            if '.' in part and not part.startswith('.') and not part.endswith('.'):
                                pkg_id = part
                                # Name is everything before the ID
                                name = ' '.join(parts[:i])
                                break
                        
                        if pkg_id and name:
                            package_data.append({
                                'name': name,
                                'id': pkg_id,
                                'current': current_ver,
                                'available': available_ver,
                                'source': source,
                                'raw': normalized
                            })
                            packages.append(normalized)
    
    return packages, package_data

def format_packages(package_data):
    """Format packages with proper column alignment."""
    if not package_data:
        return []
    
    # Calculate max widths for each column
    max_name = max(len(p['name']) for p in package_data)
    max_id = max(len(p['id']) for p in package_data)
    max_current = max(len(p['current']) for p in package_data)
    max_available = max(len(p['available']) for p in package_data)
    
    formatted = []
    for pkg in package_data:
        line = (f"{pkg['name']:<{max_name}}  "
                f"{pkg['id']:<{max_id}}  "
                f"{pkg['current']:<{max_current}}  "
                f"{pkg['available']:<{max_available}}  "
                f"{pkg['source']}")
        formatted.append(line)
    
    return formatted

def interactive_select(package_data):
    """Let user interactively select packages to upgrade."""
    if not package_data:
        return []
    
    print("\n\033[93m=== SELECT PACKAGES TO UPGRADE ===\033[0m\n")
    print("Enter package numbers to upgrade (e.g., 1 3 5-7 or 'all' or 'none'):")
    print("You can also use ranges like 1-5\n")
    
    # Display numbered list
    formatted = format_packages(package_data)
    for i, line in enumerate(formatted, 1):
        print(f"  \033[96m{i:2d}.\033[0m {line}")
    
    print()
    selection = input("\033[93mSelect: \033[0m").strip().lower()
    
    if selection == 'none' or selection == '':
        return []
    
    if selection == 'all':
        return [pkg['id'] for pkg in package_data]
    
    # Parse selection
    selected_indices = set()
    parts = selection.split()
    
    for part in parts:
        if '-' in part:
            # Range like 1-5
            try:
                start, end = map(int, part.split('-'))
                selected_indices.update(range(start, end + 1))
            except ValueError:
                print(f"\033[91mInvalid range: {part}\033[0m")
        else:
            # Single number
            try:
                selected_indices.add(int(part))
            except ValueError:
                print(f"\033[91mInvalid number: {part}\033[0m")
    
    # Get selected package IDs
    selected_ids = []
    for idx in sorted(selected_indices):
        if 1 <= idx <= len(package_data):
            selected_ids.append(package_data[idx - 1]['id'])
    
    return selected_ids

def upgrade_packages(package_ids):
    """Upgrade selected packages."""
    if not package_ids:
        print("\n\033[93mNo packages selected for upgrade.\033[0m")
        return False
    
    print(f"\n\033[92mUpgrading {len(package_ids)} package(s)...\033[0m\n")
    
    cmd = ["winget", "upgrade"] + package_ids
    result = subprocess.run(cmd, text=True, encoding='utf-8', errors='replace')
    
    if result.returncode == 0:
        print("\n\033[92mUpgrade completed successfully!\033[0m")
        return True
    else:
        print(f"\n\033[91mUpgrade failed with code {result.returncode}\033[0m")
        return False

def main():
    """Main function."""
    # Handle flags
    if '--help' in sys.argv or '-h' in sys.argv:
        print("Winget Upgrade Manager")
        print("\nUsage:")
        print("  python compare_winget_upgrades.py [OPTIONS]")
        print("\nOptions:")
        print("  --reset       Clear saved baseline")
        print("  --interactive, -i  Interactively select packages to upgrade")
        print("  --help, -h    Show this help message")
        print("\nWithout options, shows available upgrades and changes since last run.")
        return
    
    if '--reset' in sys.argv:
        PREV_FILE.unlink(missing_ok=True)
        CURR_FILE.unlink(missing_ok=True)
        print("Reset complete. Run again without --reset flag.")
        return
    
    interactive = '--interactive' in sys.argv or '-i' in sys.argv
    
    # Run winget and extract packages
    output = run_winget()
    packages, package_data = extract_packages(output)
    formatted_packages = format_packages(package_data)
    
    print(f"\nFound {len(packages)} packages available for upgrade:\n")
    
    # Display all current packages with proper formatting
    print("\033[96mCurrent upgrades available:\033[0m")
    for line in formatted_packages:
        print(f"  {line}")
    print()
    
    # Save current packages
    CURR_FILE.write_text('\n'.join(packages), encoding='utf-8')
    
    # First run
    if not PREV_FILE.exists():
        print("Baseline created.")
        PREV_FILE.write_text('\n'.join(packages), encoding='utf-8')
        
        if interactive and package_data:
            selected = interactive_select(package_data)
            upgrade_packages(selected)
        return
    
    # Load previous packages
    prev_packages = set(PREV_FILE.read_text(encoding='utf-8').strip().split('\n'))
    curr_packages = set(packages)
    
    # Find differences
    added = curr_packages - prev_packages
    removed = prev_packages - curr_packages
    
    if added or removed:
        print("\033[93m=== CHANGES DETECTED ===\033[0m\n")
        
        if added:
            # Parse and format added packages
            added_data = []
            for pkg in added:
                parts = pkg.split()
                if len(parts) >= 5:
                    source = parts[-1]
                    available_ver = parts[-2]
                    current_ver = parts[-3]
                    
                    pkg_id = None
                    for i, part in enumerate(parts[:-3]):
                        if '.' in part and not part.startswith('.') and not part.endswith('.'):
                            pkg_id = part
                            name = ' '.join(parts[:i])
                            break
                    
                    if pkg_id and name:
                        added_data.append({
                            'name': name,
                            'id': pkg_id,
                            'current': current_ver,
                            'available': available_ver,
                            'source': source
                        })
            
            formatted_added = format_packages(added_data)
            print("\033[92mNew packages available for upgrade:\033[0m")
            for line in formatted_added:
                print(f"  \033[92m+ {line}\033[0m")
            print()
        
        if removed:
            # Parse and format removed packages
            removed_data = []
            for pkg in removed:
                parts = pkg.split()
                if len(parts) >= 5:
                    source = parts[-1]
                    available_ver = parts[-2]
                    current_ver = parts[-3]
                    
                    pkg_id = None
                    for i, part in enumerate(parts[:-3]):
                        if '.' in part and not part.startswith('.') and not part.endswith('.'):
                            pkg_id = part
                            name = ' '.join(parts[:i])
                            break
                    
                    if pkg_id and name:
                        removed_data.append({
                            'name': name,
                            'id': pkg_id,
                            'current': current_ver,
                            'available': available_ver,
                            'source': source
                        })
            
            formatted_removed = format_packages(removed_data)
            print("\033[96mPackages no longer needing upgrade:\033[0m")
            for line in formatted_removed:
                print(f"  \033[96m- {line}\033[0m")
            print()
    else:
        print("\033[92m=== NO CHANGES ===\033[0m\n")
    
    # Interactive mode
    if interactive and package_data:
        selected = interactive_select(package_data)
        if upgrade_packages(selected):
            # Refresh the package list after upgrade
            print("\n\033[96mRefreshing package list...\033[0m")
            output = run_winget()
            packages, _ = extract_packages(output)
            CURR_FILE.write_text('\n'.join(packages), encoding='utf-8')
    
    # Update baseline
    PREV_FILE.write_text('\n'.join(packages), encoding='utf-8')

if __name__ == '__main__':
    main()