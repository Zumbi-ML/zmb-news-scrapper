import csv
import random

def selecionar_urls_aleatorias(arquivo_entrada, arquivo_saida, quantidade=2000):
    # Lê todas as URLs do arquivo
    with open(arquivo_entrada, 'r', newline='', encoding='utf-8') as arquivo:
        leitor = csv.reader(arquivo)
        # Pula o cabeçalho se existir
        cabecalho = next(leitor, None)
        urls = [linha[0] for linha in leitor]
    
    # Verifica se há URLs suficientes
    if len(urls) < quantidade:
        print(f"Aviso: O arquivo contém apenas {len(urls)} URLs. Serão selecionadas todas.")
        quantidade = len(urls)
    
    # Seleciona URLs aleatórias
    urls_aleatorias = random.sample(urls, quantidade)
    
    # Escreve as URLs selecionadas no novo arquivo
    with open(arquivo_saida, 'w', newline='', encoding='utf-8') as arquivo:
        escritor = csv.writer(arquivo)
        if cabecalho:
            escritor.writerow(cabecalho)
        for url in urls_aleatorias:
            escritor.writerow([url])
    
    print(f"{quantidade} URLs selecionadas aleatoriamente e salvas em {arquivo_saida}")

# Uso do script
arquivo_original = './data/URLs/URL_Collection.csv'  # Substitua pelo nome do seu arquivo
arquivo_saida = 'tmp/sampled_URLs.csv'
selecionar_urls_aleatorias(arquivo_original, arquivo_saida)