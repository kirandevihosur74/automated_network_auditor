"""
Pytest configuration and shared fixtures for Network Auditor tests.
"""

import pytest
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))


@pytest.fixture
def sample_intent_yaml():
    """Return sample intent YAML content for testing."""
    return """
network_name: Test Network
description: Test network for unit testing
version: "1.0.0"

global_vlans:
  - id: 10
    name: MGMT
    description: Management Network
  - id: 20
    name: PROD
    description: Production

switches:
  spine1:
    hostname: spine1
    role: spine
    management_ip: 172.20.20.11
    platform: arista_eos
    bgp:
      local_asn: 65100
      router_id: 10.255.0.1
      neighbors:
        - neighbor_ip: 10.0.1.1
          remote_asn: 65001
          description: leaf1-eth1
        - neighbor_ip: 10.0.2.1
          remote_asn: 65002
          description: leaf2-eth1
    interfaces:
      - name: Ethernet1
        description: TO_LEAF1
        ip_address: 10.0.1.0/31
        enabled: true
    vlans: []

  leaf1:
    hostname: leaf1
    role: leaf
    management_ip: 172.20.20.21
    platform: arista_eos
    bgp:
      local_asn: 65001
      router_id: 10.255.1.1
      neighbors:
        - neighbor_ip: 10.0.1.0
          remote_asn: 65100
          description: spine1-eth1
    interfaces:
      - name: Ethernet1
        description: TO_SPINE1
        ip_address: 10.0.1.1/31
        enabled: true
    vlans:
      - 10
      - 20

audit_settings:
  ssh_username: admin
  ssh_password: admin
  ssh_timeout: 30
  strict_bgp_check: true
  strict_vlan_check: true
  report_output: output/reports/test_report.md
"""


@pytest.fixture
def intent_file(tmp_path, sample_intent_yaml):
    """Create a temporary intent file for testing."""
    intent_file = tmp_path / "test_intent.yml"
    intent_file.write_text(sample_intent_yaml)
    return intent_file


@pytest.fixture
def mock_bgp_response_pass():
    """Return mock BGP response for passing scenario."""
    return {
        "vrfs": {
            "default": {
                "peers": {
                    "10.0.1.1": {
                        "peerState": "Established",
                        "asn": 65001,
                        "msgReceived": 1234,
                        "msgSent": 5678,
                        "prefixReceived": 5,
                    },
                    "10.0.2.1": {
                        "peerState": "Established",
                        "asn": 65002,
                        "msgReceived": 2345,
                        "msgSent": 6789,
                        "prefixReceived": 3,
                    },
                }
            }
        }
    }


@pytest.fixture
def mock_vlan_response_pass():
    """Return mock VLAN response for passing scenario."""
    return {
        "vlans": {
            "10": {"name": "MGMT", "status": "active", "interfaces": []},
            "20": {"name": "PROD", "status": "active", "interfaces": []},
        }
    }
