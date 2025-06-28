# cli.py
import argparse
from main import run

def main():
    parser = argparse.ArgumentParser(description="ZMB Newslink Scrapper CLI")
    parser.add_argument("--config", default="config.yaml", help="Caminho do arquivo de configuração")
    args = parser.parse_args()
    run(args.config)

if __name__ == "__main__":
    main()
