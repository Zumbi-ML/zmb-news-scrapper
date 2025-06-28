# 📰 Newslink Collector  

**Automatizado | Crawling Adaptável | Redis-backed**  

![Python](https://img.shields.io/badge/Python-3.8%2B-blue)
![Redis](https://img.shields.io/badge/Redis-6.2%2B-red)
![License](https://img.shields.io/badge/License-MIT-green)

Coletor de links de notícias da Folha de S.Paulo com:  
- 🕷️ **Crawling em largura adaptável** (profundidade configurável).  
- 🗃️ Armazenamento escalável em **Redis** (links visitados + fila de tarefas).  
- 🔌 **Pronto para integração** via API (FastAPI futura).  

---

## 🏗️ Arquitetura  
```mermaid  
flowchart LR  
    A[main.py] --> B[DepthQueue]  
    B --> C[LinkExtractor]  
    C --> D[(Redis)]  
    D --> E[API Futura]  
```  

---

## 📂 Estrutura do Projeto  
```bash
zmb-naive-newslink-collector/
├── api.py                  # [Futuro] FastAPI para REST (ex: /queue/next)
├── main.py                 # Orchestrador: inicia crawler + gerencia fila Redis
├── pytest.ini              # Configuração do Pytest
├── requirements.txt        # Dependências Python
├── src/crawler/  
│   ├── __init__.py  
│   ├── depth_queue.py      # Lógica de profundidade (BFS adaptativo)  
│   ├── link_extractor.py   # Filtra links .shtml (regex/BeautifulSoup)  
│   └── redis_store.py      # Redis: SADD visited_links, LPUSH pending_links  
└── tests/                  # Testes unitários (pytest)  
    ├── test_depth_queue.py  
    ├── test_link_extractor.py  
    └── test_redis_store.py  
```

---

## 🔧 Instalação  

### Pré-requisitos  
```bash
python3 --version  # 3.8+  
redis-cli --version  # 6.2+  
```

### 1. Clone o repositório  
```bash
git clone https://github.com/j3ffsilva/zmb-naive-newslink-collector.git  
cd zmb-naive-newslink-collector  
```

### 2. Ambiente virtual  
```bash
python3 -m venv venv  
source venv/bin/activate  # Linux/macOS  
# .\venv\Scripts\activate  # Windows  
```

### 3. Dependências  
```bash
pip install -r requirements.txt  
```

### 4. Redis (Ubuntu)  
```bash
sudo apt update && sudo apt install redis-server  
sudo systemctl enable --now redis-server  
redis-cli ping  # Deve retornar "PONG"  
```

#### Configuração opcional:  
Edite `/etc/redis/redis.conf` para:  
- Ajustar `maxmemory 500mb`  
- Habilitar persistência: `save 60 1000`  

---

## 🚀 Execução  

### Coletor principal  
```bash
# Com profundidade personalizada (padrão: 5):  
MAX_DEPTH=3 PYTHONPATH=src python main.py  

# Output esperado:  
# [INFO] Enfileirado: https://www.folha.uol.com.br  
# [DEBUG] Depth 1: 23 links novos  
```

### Consultas úteis no Redis  
```bash
redis-cli  
```  
```redis
SCARD visited_links        # Total de links visitados  
LRANGE pending_links 0 4  # Próximos 5 links na fila  
SMEMBERS visited_links    # Todos os URLs visitados  
TTL pending_links         # Tempo de vida da fila  
```

---

## 🧪 Testes  
```bash
# Executar todos os testes:  
PYTHONPATH=src pytest  

# Com cobertura:  
pytest --cov=src/crawler --cov-report=term-missing  

# Padrão para novos testes:  
# tests/test_<módulo>_<funcionalidade>.py (ex: test_depth_queue_priority.py)  
```

---

## 📚 Como citar  
```bibtex  
@misc{silva2025newslink,  
  title = {Newslink Collector (Folha de S.Paulo)},  
  author = {Silva, Jefferson de Oliveira},  
  year = {2025},  
  url = {https://github.com/j3ffsilva/zmb-naive-newslink-collector},  
  note = {Crawler adaptativo com Redis para coleta de notícias}  
}  
```

---

## 📜 Licença  
MIT License. Veja [LICENSE](LICENSE) para detalhes
```