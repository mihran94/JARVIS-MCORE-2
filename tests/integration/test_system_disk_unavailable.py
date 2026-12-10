"""Disk counters denied by Windows must not disconnect the HUD."""


def test_system_endpoint_degrades_when_disk_counter_is_unavailable(api_client, monkeypatch):
    from jarvis.diagnostics import system_stats

    def denied(_path):
        raise PermissionError('synthetic denial of disk usage')

    monkeypatch.setattr(system_stats.shutil, 'disk_usage', denied)
    client, _csrf = api_client
    response = client.get('/api/system')
    assert response.status_code == 200
    view = response.json()
    assert view['disk_total_bytes'] is None
    assert view['disk_free_bytes'] is None
    assert view['profile'] == 'lite'
