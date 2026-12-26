# endereços prováveis; o robô só usa o site se o nome do espaço aparecer na página
S = """Theatro Municipal de São Paulo|theatromunicipal.org.br
Juventus Live Hall|juventuslivehall.com.br
Bar Templo|bartemplo.com.br
Bourbon Street Music Club|bourbonstreet.com.br
JazzB|jazzb.net
Teatro Bibi Ferreira|teatrobibiferreira.com.br
Teatro Youtube|teatroyoutube.com.br
Audio|audiosp.com.br
Teatro Santa Cruz|teatrosantacruz.com.br
Cine Joia|cinejoia.art.br
Teatro UNICID|teatrounicid.com.br
Carioca Club Pinheiros|cariocaclub.com.br
The Cavern Pub|thecavernpub.com.br
Teatro Bradesco|teatrobradesco.com.br
Teatro Jardim Sul|teatrojardimsul.com.br
Teatro Fernando Torres|teatrofernandotorres.com.br
Casa Rockambole|casarockambole.com.br
Teatro Gamaro|teatrogamaro.com.br
Terra SP|terrasp.com
Hangar 110|hangar110.com.br
Mercado Livre Arena Pacaembu|mercadolivrearenapacaembu.com
Casa Natura Musical|casanaturamusical.com.br
Vibra São Paulo|vibrasaopaulo.com
Theatro São Pedro|theatrosaopedro.org.br
WTC Events Center|wtceventscenter.com.br
Autódromo de Interlagos|autodromodeinterlagos.com.br
APCD|apcd.org.br
CTN - Centro de Tradições Nordestinas|ctn.org.br
Teatro Renault|teatrorenault.com.br
Bona Casa de Música|bona.art.br
São Paulo Expo|saopauloexpo.com.br
Cubo Itaú|cubo.network
Teatro Cultura Artística|culturaartistica.org
Komplexo Tempo|komplexotempo.com.br
Estância Alto da Serra|estanciaaltodaserra.com.br
Nubank Parque|allianzparque.com.br
Suhai Music Hall|suhaimusichall.com.br
Transamerica Expo Center|transamericaexpo.com.br
Centro de Convenções Frei Caneca|convencoesfreicaneca.com.br
Centro de Convenções Rebouças|convencoesreboucas.com.br
Tivoli Mofarrej - São Paulo|tivolihotels.com/pt/tivoli-mofarrej-sao-paulo
Estádio do MorumBIS|saopaulofc.net
Tokio Marine Hall|tokiomarinehall.com.br
Centro de Eventos São Luís|ceventossaoluis.com.br
Milenium Centro de Convenções|mileniumcentrodeconvencoes.com.br
Fundação Bienal de São Paulo|bienal.org.br
Hotel Panamby São Paulo|panamby.com.br
Amcham Business Center|amcham.com.br
Palácio Tangará|oetkercollection.com/pt/hoteis/palacio-tangara
Jockey Club de São Paulo|jockeysp.com.br
FECAP|fecap.br
Espaço Immensità|espacoimmensita.com.br"""
SITES = {n: "https://" + ("" if d.count(".") > 2 and not d.endswith(".br") else "www.") + d + ("" if "/" in d else "/") for n, d in (l.split("|") for l in S.split("\n"))}
