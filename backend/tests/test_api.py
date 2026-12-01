import importlib, os, sys
from fastapi.testclient import TestClient

def test_lead_and_admin(tmp_path, monkeypatch):
    monkeypatch.setenv('DATABASE_PATH', str(tmp_path / 'test.db'))
    monkeypatch.setenv('ADMIN_PASSWORD', 'test-password')
    monkeypatch.setenv('SESSION_SECRET', 'test-secret')
    sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
    import main
    importlib.reload(main)
    client = TestClient(main.app)
    data = {'name':'Иван','phone':'+7 999 123-45-67','car':'BMW M4','service':'Полировка','car_class':'Седан','options':['Антидождь']}
    assert client.get('/api/admin/leads').status_code == 401
    assert client.post('/api/leads',json={**data,'phone':'123'}).status_code == 422
    result = client.post('/api/leads',json=data)
    assert result.status_code == 201 and result.json()['price'] == 22700
    assert client.post('/api/admin/login',json={'password':'wrong'}).status_code == 401
    assert client.post('/api/admin/login',json={'password':'test-password'}).status_code == 200
    leads=client.get('/api/admin/leads').json()
    assert len(leads)==1 and leads[0]['status']=='Новая' and leads[0]['car']=='BMW M4'
    assert client.patch('/api/admin/leads/1',json={'status':'В работе'}).status_code == 200
    assert client.get('/api/admin/leads').json()[0]['status']=='В работе'
    assert client.patch('/api/admin/leads/999',json={'status':'Завершена'}).status_code == 404
    old_session = client.cookies.get('admin_session')
    client.post('/api/admin/logout')
    client.cookies.set('admin_session', old_session)
    assert client.get('/api/admin/leads').status_code == 401
    client.cookies.clear()
    assert client.post('/api/admin/login',json={'password':'неверный пароль'}).status_code == 401
    assert client.get('/api/admin/leads').status_code == 401
