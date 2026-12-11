import pytest

from app.agent_connectors import AgentConnector, ConnectorCapabilities, ConnectorRegistry, ConnectorRegistryError


class FakeConnector(AgentConnector):
    connector_id = "fake"
    display_name = "Fake connector"
    capabilities = ConnectorCapabilities(identity=True, sessions=True)

    def health(self):
        return True

    def collect(self):
        return iter(())


def test_register_and_list_capabilities():
    registry = ConnectorRegistry()
    registry.register(FakeConnector())
    result = registry.list_connectors()
    assert result == [{
        "connector_id": "fake",
        "display_name": "Fake connector",
        "available": True,
        "capabilities": {
            "identity": True, "sessions": True, "instructions": False,
            "tool_activity": False, "results": False,
        },
    }]


def test_duplicate_registration_rejected():
    registry = ConnectorRegistry()
    registry.register(FakeConnector())
    with pytest.raises(ConnectorRegistryError, match="already registered"):
        registry.register(FakeConnector())


def test_unknown_connector_rejected():
    with pytest.raises(ConnectorRegistryError, match="unknown connector"):
        ConnectorRegistry().get("missing")


def test_unregister_is_idempotent():
    registry = ConnectorRegistry()
    registry.register(FakeConnector())
    assert registry.unregister("fake") is True
    assert registry.unregister("fake") is False


def test_collect_all_skips_unhealthy_connectors():
    class Offline(FakeConnector):
        connector_id = "offline"
        def health(self):
            return False
        def collect(self):
            raise AssertionError("must not collect from unhealthy connector")
    registry = ConnectorRegistry()
    registry.register(Offline())
    assert list(registry.collect_all()) == []
