# 🔍 Automated Network Auditor (ANA)

> **Intent-Based Network Compliance Checking for Leaf-Spine Data Center Fabrics**

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Containerlab](https://img.shields.io/badge/containerlab-supported-green.svg)](https://containerlab.dev/)
[![Arista cEOS](https://img.shields.io/badge/arista-cEOS-blue.svg)](https://www.arista.com/)

---

## 📋 Overview

ANA (Automated Network Auditor) is a production-grade network compliance tool designed for **Network Production Engineering (NPE)** environments. It implements the **Intent-Based Networking (IBN)** philosophy, where the network's desired state is defined declaratively and continuously validated against the actual operational state.

### Key Features

- 🏗️ **Leaf-Spine Topology**: Pre-configured for modern data center architectures
- 📝 **Intent as Code**: YAML-based Source of Truth with Pydantic validation
- 🔄 **Live State Comparison**: SSH-based polling using Scrapli with JSON output parsing
- 📊 **Beautiful Reports**: Rich CLI tables and detailed Markdown reports
- 🐳 **Lab Ready**: Containerlab topology for safe testing and development

---

## 🎯 Intent-Based Networking Philosophy

> *"The network should match the intent, not the other way around."*

Traditional network management is **imperative**: engineers configure devices directly, and documentation often becomes stale. Intent-Based Networking flips this model:

```
┌─────────────────┐      ┌─────────────────┐      ┌─────────────────┐
│   Intent File   │──────▶   Audit Engine  │──────▶    Reports      │
│ (Desired State) │      │   (Comparison)  │      │  (Deviations)   │
└─────────────────┘      └────────┬────────┘      └─────────────────┘
                                  │
                                  ▼
                         ┌─────────────────┐
                         │  Live Network   │
                         │ (Actual State)  │
                         └─────────────────┘
```

### Benefits

1. **Single Source of Truth**: The `intent.yml` file IS the documentation
2. **Drift Detection**: Automatically catch configuration drift
3. **Audit Compliance**: Prove network state meets requirements
4. **Change Validation**: Verify changes match expectations

---

## 🏗️ Architecture

### Topology

```
           ┌─────────────┐     ┌─────────────┐
           │   spine1    │     │   spine2    │
           │   AS65100   │     │   AS65100   │
           │ 172.20.20.11│     │ 172.20.20.12│
           └──────┬──────┘     └──────┬──────┘
                  │                   │
          ┌───────┼───────────────────┼───────┐
          │       │                   │       │
    ┌─────┴─────┐ │             ┌─────┴─────┐ │
    │   leaf1   │─┘             │   leaf2   │─┘
    │  AS65001  │               │  AS65002  │
    │172.20.20.21               │172.20.20.22
    └───────────┘               └───────────┘
```

### Components

| Component | Purpose |
|-----------|---------|
| `intent.yml` | Source of Truth - defines desired network state |
| `models.py` | Pydantic schemas for data validation |
| `auditor.py` | Main audit engine with Scrapli connectivity |
| `topology.clab.yml` | Containerlab topology definition |
| `configs/` | Switch startup configurations |

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.10+**
- **Docker** (for Containerlab)
- **Containerlab** ([installation guide](https://containerlab.dev/install/))
- **Arista cEOS image** (free registration at [arista.com](https://www.arista.com/en/support/software-download))

### 1. Clone and Setup

```bash
# Clone the repository
git clone <repository-url>
cd automated_network_auditor

# Create virtual environment
python -m venv venv
source venv/bin/activate  # Linux/Mac
# or: .\venv\Scripts\activate  # Windows

# Install dependencies
pip install -r requirements.txt
```

### 2. Import Arista cEOS Image

```bash
# Import the cEOS image to Docker
docker import cEOS64-lab-4.28.0F.tar.xz ceos:latest

# Verify the image
docker images | grep ceos
```

### 3. Deploy the Lab

```bash
# Deploy the Containerlab topology
sudo containerlab deploy -t topology.clab.yml

# Verify containers are running
docker ps | grep clab-ana-fabric

# Check connectivity (wait ~2 minutes for switches to boot)
ping 172.20.20.11  # spine1
ping 172.20.20.21  # leaf1
```

### 4. Run the Auditor

```bash
# Run with default intent file
python auditor.py

# Run with verbose output
python auditor.py --verbose

# Use custom intent file
python auditor.py --intent custom_intent.yml

# 🎯 DEMO MODE: Run without real network devices (perfect for interviews!)
python auditor.py --mock --verbose
```

> **💡 Tip for Mac Users:** Containerlab doesn't support macOS natively. Use `--mock` mode to demonstrate the tool without real switches!

---

## 📁 File Structure

```
automated_network_auditor/
├── auditor.py           # Main audit engine
├── models.py            # Pydantic data models
├── intent.yml           # Source of Truth (desired state)
├── topology.clab.yml    # Containerlab topology
├── requirements.txt     # Python dependencies
├── README.md            # This file
├── summary_report.md    # Generated audit report
└── configs/             # Switch startup configurations
    ├── spine1.cfg
    ├── spine2.cfg
    ├── leaf1.cfg
    └── leaf2.cfg
```

---

## 📝 Intent File Structure

The `intent.yml` file defines the **desired state** of your network:

```yaml
network_name: "ANA Data Center Fabric"
version: "1.0.0"

global_vlans:
  - id: 10
    name: "MGMT"
  - id: 20
    name: "PROD"
  - id: 30
    name: "DEV"

switches:
  spine1:
    hostname: "spine1"
    role: "spine"
    management_ip: "172.20.20.11"
    bgp:
      local_asn: 65100
      router_id: "10.255.0.1"
      neighbors:
        - neighbor_ip: "10.0.1.1"
          remote_asn: 65001
        - neighbor_ip: "10.0.2.1"
          remote_asn: 65002
    vlans: []  # Spines don't have VLANs

  leaf1:
    hostname: "leaf1"
    role: "leaf"
    management_ip: "172.20.20.21"
    bgp:
      local_asn: 65001
      neighbors:
        - neighbor_ip: "10.0.1.0"
          remote_asn: 65100
    vlans: [10, 20, 30]  # Leaf switches have VLANs

audit_settings:
  ssh_username: "admin"
  ssh_password: "admin"
  strict_bgp_check: true
  strict_vlan_check: true
```

---

## 📊 Sample Output

### Console Output (Rich)

![Audit Output Screenshot](output/screenshots/output_result.png)

*Screenshot showing the Network Auditor running multiple demo scenarios with Pass, Fail, and Unreachable states.*

<details>
<summary>📋 Click to see text output</summary>

```
╭──────────────────────────────────────────────────────╮
│           Automated Network Auditor (ANA)            │
│      Intent-Based Network Compliance Checking        │
╰──────────────────────────────────────────────────────╯

Loading intent file: intent.yml
✓ Loaded intent for ANA Data Center Fabric with 4 switches

╭─────────────────────────────────────────────────────╮
│              Auditing ANA Data Center Fabric        │
│     2-Spine, 2-Leaf eBGP EVPN Fabric for Meta NPE   │
╰─────────────────────────────────────────────────────╯

╭─────────────── ✓ Audit Report ───────────────╮
│ Network: ANA Data Center Fabric              │
│ Timestamp: 2026-01-16T10:30:00               │
│                                              │
│ Summary:                                     │
│   • Total Switches: 4                        │
│   • Passed: 4                                │
│   • Failed: 0                                │
│   • Unreachable: 0                           │
╰──────────────────────────────────────────────╯

        Switch Audit Results
┏━━━━━━━━━┳━━━━━━━━┳━━━━━┳━━━━━━━┳━━━━━━━━━━━━┓
┃ Switch  ┃ Status ┃ BGP ┃ VLANs ┃ Deviations ┃
┡━━━━━━━━━╇━━━━━━━━╇━━━━━╇━━━━━━━╇━━━━━━━━━━━━┩
│ spine1  │ PASS   │  ✓  │   ✓   │ None       │
│ spine2  │ PASS   │  ✓  │   ✓   │ None       │
│ leaf1   │ PASS   │  ✓  │   ✓   │ None       │
│ leaf2   │ PASS   │  ✓  │   ✓   │ None       │
└─────────┴────────┴─────┴───────┴────────────┘

✓ Report written to summary_report.md
```

</details>

### Markdown Report (`summary_report.md`)

| Switch | Status | BGP | VLANs | Deviations |
|--------|--------|-----|-------|------------|
| spine1 | ✅ PASS | ✅ | ✅ | None |
| spine2 | ✅ PASS | ✅ | ✅ | None |
| leaf1 | ✅ PASS | ✅ | ✅ | None |
| leaf2 | ❌ DOWN | N/A | N/A | SSH connection failed |

---

## 🔧 Audit Logic

### BGP Audit
1. Retrieves live BGP summary via `show ip bgp summary | json`
2. Compares neighbor count against intent
3. Identifies missing/extra neighbors
4. Checks neighbor establishment state

### VLAN Audit
1. Retrieves live VLAN config via `show vlan | json`
2. Compares VLAN IDs against intent
3. Identifies missing/extra VLANs
4. Spine switches auto-pass (no VLANs expected)

### Reachability Handling
- If SSH fails, switch is marked as **DOWN/UNREACHABLE**
- Error message is captured and reported
- Unreachable switches count as audit failures

---

## 🛠️ Development

### Running Tests

```bash
# Install dev dependencies
pip install pytest pytest-cov

# Run tests
pytest tests/ -v --cov=.
```

### Adding New Audit Checks

1. Add new fields to `intent.yml` and corresponding Pydantic models
2. Implement `_audit_<feature>()` method in `NetworkAuditor`
3. Add results to `SwitchAuditResult` model
4. Update report generation methods

---

## 🔒 Security Notes

- SSH credentials are stored in `intent.yml` - use environment variables in production
- Consider using SSH keys instead of passwords
- The auditor uses `auth_strict_key=False` for lab environments - enable in production

---

## 📚 References

- [Containerlab Documentation](https://containerlab.dev/)
- [Scrapli Documentation](https://carlmontanari.github.io/scrapli/)
- [Arista EOS Documentation](https://www.arista.com/en/support/product-documentation)
- [Pydantic Documentation](https://docs.pydantic.dev/)
