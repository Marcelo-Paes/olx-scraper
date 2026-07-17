import streamlit as st
from playwright.sync_api import sync_playwright
import pandas as pd
import sys
import asyncio
import io
# Força a instalação do Playwright/Chromium se ele não for encontrado ao iniciar
if not os.path.exists('/opt/render/.cache/ms-playwright'):
    subprocess.run(["playwright", "install", "chromium"])
# ==========================================
# CORREÇÃO OBRIGATÓRIA PARA WINDOWS
# ==========================================
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

st.set_page_config(page_title="Buscador Avançado: OLX & Facebook", page_icon="🚘", layout="wide")

def buscar_carros_ambos(termo_busca, p_min, p_max):
    termo_olx = termo_busca.replace(' ', '+')
    termo_fb = termo_busca.replace(' ', '%20')
    
    limite = 15 
    carros_encontrados = []
    
    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,  # <--- Mude para True
            args=['--disable-blink-features=AutomationControlled']
        )
        
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={'width': 1280, 'height': 720},
            locale='pt-BR',
            timezone_id='America/Sao_Paulo',
            geolocation={'longitude': -46.6333, 'latitude': -23.5505},
            permissions=['geolocation'],
            extra_http_headers={'Accept-Language': 'pt-BR,pt;q=0.9'}
        )
        
        context.add_cookies([{
            'name': 'locale',
            'value': 'pt_BR',
            'domain': '.facebook.com',
            'path': '/'
        }])
        
        page = context.new_page()
        
        # ==========================================
        # 1. BUSCA NA OLX
        # ==========================================
        try:
            url_olx = f"https://www.olx.com.br/estado-sp?q={termo_olx}"
            if p_min > 0: url_olx += f"&ps={p_min}"
            if p_max > 0: url_olx += f"&pe={p_max}"
                
            page.goto(url_olx)
            page.wait_for_selector('a[data-testid="adcard-link"]', timeout=10000)
            
            for i in range(1, 6):
                page.evaluate(f"window.scrollTo(0, {i * 800})")
                page.wait_for_timeout(500)
                
            cartoes_olx = page.locator('li').filter(has=page.locator('a[data-testid="adcard-link"]')).all()
            if not cartoes_olx:
                cartoes_olx = page.locator('.olx-adcard').all()
            
            contador_olx = 0
            for cartao in cartoes_olx:
                if contador_olx >= limite: break
                    
                try:
                    link_elemento = cartao.locator('a[data-testid="adcard-link"]').first
                    if link_elemento.count() == 0: continue
                    link = link_elemento.get_attribute('href')
                    
                    titulo_elemento = cartao.locator('h2').first
                    titulo = titulo_elemento.inner_text().strip() if titulo_elemento.count() > 0 else ""
                    if not titulo: continue
                    
                    imagem = ""
                    img_tag = cartao.locator('img[src*="olx.com.br/thumbs"]').first
                    
                    if img_tag.count() > 0:
                        imagem = img_tag.get_attribute('src')
                    else:
                        source_tag = cartao.locator('source[srcset*="olx.com.br/thumbs"]').first
                        if source_tag.count() > 0:
                            srcset = source_tag.get_attribute('srcset')
                            if srcset:
                                imagem = srcset.split(',')[0].strip().split(' ')[0]
                    
                    texto_bruto = cartao.inner_text()
                    linhas = [l.strip() for l in texto_bruto.split('\n') if l.strip()]
                    preco = "R$ ---"
                    localizacao = "São Paulo (Estado)"
                    
                    for linha in linhas:
                        if "R$" in linha:
                            preco = linha
                        elif " | " in linha and ("Hoje" in linha or "Ontem" in linha or ":" in linha):
                            localizacao = linha.split(' | ')[0]
                        elif "DDD" in linha and len(linha) < 15:
                            localizacao = linha.split(' - ')[0]
                            
                    carros_encontrados.append({
                        "Imagem": imagem,
                        "Título": titulo,
                        "Preço": preco,
                        "Localização": localizacao,
                        "Link": link,
                        "Fonte": "💜 OLX"
                    })
                    contador_olx += 1
                except Exception:
                    continue
        except Exception as e:
            st.error(f"Erro na OLX: {e}")

        # ==========================================
        # 2. BUSCA NO FACEBOOK MARKETPLACE
        # ==========================================
        try:
            url_fb = f"https://www.facebook.com/marketplace/113390938672196/search/?query={termo_fb}"
            if p_min > 0: url_fb += f"&minPrice={p_min}"
            if p_max > 0: url_fb += f"&maxPrice={p_max}"
                
            page.goto(url_fb)
            page.wait_for_timeout(3000)
            
            for i in range(1, 6):
                page.evaluate(f"window.scrollTo(0, {i * 1000})")
                page.wait_for_timeout(600)
            
            cartoes_fb = page.locator('a[href*="/marketplace/item/"]').all()
            
            contador_fb = 0
            for cartao in cartoes_fb:
                if contador_fb >= limite: break
                    
                try:
                    link_parcial = cartao.get_attribute('href')
                    link = "https://www.facebook.com" + link_parcial.split('?')[0]
                    
                    img_tag_fb = cartao.locator('img').first
                    imagem = img_tag_fb.get_attribute('src') if img_tag_fb.count() > 0 else ""
                    
                    texto_bruto = cartao.inner_text()
                    linhas = [l.strip() for l in texto_bruto.split('\n') if l.strip()]
                    if not linhas: continue
                        
                    preco = "R$ ---"
                    titulo = "Sem título"
                    localizacao = "Não informada"
                    
                    for i, linha in enumerate(linhas):
                        if "R$" in linha:
                            preco = linha
                            if i + 1 < len(linhas):
                                titulo = linhas[i+1]
                            if i + 2 < len(linhas):
                                localizacao = linhas[i+2]
                            break
                            
                    if preco == "R$ ---" and len(linhas) >= 3:
                        preco = linhas[0] if any(char.isdigit() for char in linhas[0]) else "Sob consulta"
                        titulo = linhas[1]
                        localizacao = linhas[2]

                    if not titulo or titulo == "Sem título":
                        continue

                    carros_encontrados.append({
                        "Imagem": imagem,
                        "Título": titulo,
                        "Preço": preco,
                        "Localização": localizacao,
                        "Link": link,
                        "Fonte": "💙 Facebook"
                    })
                    contador_fb += 1
                except Exception:
                    continue
        except Exception as e:
            st.error(f"Erro no Facebook: {e}")

        finally:
            browser.close()
            
    return pd.DataFrame(carros_encontrados)

# ==========================================
# INTERFACE DO USUÁRIO
# ==========================================
st.title("🚘 Buscador Avançado (15 por Plataforma)")

col_busca, col_min, col_max = st.columns([2, 1, 1])
with col_busca:
    termo = st.text_input("Qual carro você procura?", placeholder="Ex: Corolla")
with col_min:
    preco_minimo = st.number_input("Preço Mínimo (R$)", min_value=0, value=10000, step=1000)
with col_max:
    preco_maximo = st.number_input("Preço Máximo (R$)", min_value=0, value=30000, step=1000)

if st.button("Buscar Ofertas", type="primary"):
    if termo:
        with st.spinner("Extraindo até 30 ofertas. Organizando visual da tabela..."):
            df = buscar_carros_ambos(termo, preco_minimo, preco_maximo)
            
            if not df.empty:
                st.success(f"Busca concluída! Mostrando {len(df)} veículos.")
                
                buffer = io.BytesIO()
                with pd.ExcelWriter(buffer, engine='openpyxl') as writer:
                    df.to_excel(writer, index=False, sheet_name='Ofertas')
                    
                st.download_button(
                    label="📥 Baixar Planilha Excel",
                    data=buffer.getvalue(),
                    file_name=f"ofertas_{termo.replace(' ', '_')}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    type="secondary"
                )
                
                st.write("---")
                
                df_visual = df.copy()
                
                # ==========================================
                # IMAGENS ALINHADAS (Width e Height Fixos)
                # ==========================================
                df_visual['Imagem'] = df_visual['Imagem'].apply(
                    lambda x: f'<img src="{x}" style="width:160px; height:120px; border-radius:8px; object-fit:cover;" referrerpolicy="no-referrer">' if x else 'Sem foto'
                )
                
                df_visual['Link'] = df_visual['Link'].apply(
                    lambda x: f'<a href="{x}" target="_blank" style="background-color:#1E90FF; color:white; padding:6px 12px; text-decoration:none; border-radius:4px; font-weight:bold;">Abrir Anúncio</a>'
                )
                
                tabela_html = df_visual.to_html(escape=False, index=False)
                st.markdown(tabela_html, unsafe_allow_html=True)
                
            else:
                st.error("Nenhum resultado encontrado com esses filtros.")
    else:
        st.error("Digite o nome de um carro para buscar.")
