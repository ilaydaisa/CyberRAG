# CyberRAG --- Yerel Siber Güvenlik Bilgi Asistanı

CyberRAG, savunma odaklı siber güvenlik bilgileri için geliştirilmiş
yerel bir Retrieval-Augmented Generation (RAG) uygulamasıdır. Microsoft
Foundry Local kullanarak hem embedding hem de sohbet modelini
kullanıcının Windows bilgisayarında yerel olarak çalıştırır.
Kullanıcının sorusuyla ilgili bilgileri yerel siber güvenlik bilgi
tabanından getirir ve elde edilen bağlama dayanarak kaynaklarıyla
birlikte cevap üretir.

Proje; Blue Team, SOC ve DFIR alanlarına yönelik eğitim amaçlı bir bilgi
asistanı olarak tasarlanmıştır. Mevcut bilgi tabanı SOC temelleri, SIEM
ve log analizi, Sysmon olayları, olay müdahalesi, DFIR, MITRE ATT&CK,
phishing analizi, malware analizi, ağ trafiği analizi ve privilege
escalation tespiti gibi konuları kapsamaktadır.

## Temel Özellikler

-   Microsoft Foundry Local ile yerel model çalıştırma
-   Sohbet modeli olarak `qwen2.5-7b`
-   Embedding modeli olarak `qwen3-embedding-0.6b`
-   Doküman parçalarının ve embedding'lerin SQLite üzerinde saklanması
-   Cosine Similarity ile Top-K = 3 retrieval
-   Getirilen siber güvenlik dokümanlarına dayalı cevap üretimi
-   Her cevapla birlikte kaynak dosyaların gösterilmesi
-   Streamlit arayüzünde similarity skorlarıyla Retrieval Details bölümü
-   Türkçe ve İngilizce soru desteği
-   "Peki Event ID 22?" ve "Bunların farkı nedir?" gibi açık follow-up
    sorularında konuşma bağlamının kullanılması
-   Sohbet geçmişi ve birden fazla sohbet desteği
-   Modelleri yeniden yüklemeden New Chat oluşturma
-   Streamlit ile model cache mekanizması
-   Cevap oluşturulurken metinsiz loading göstergesi
-   Debug retrieval çıktısı sunabilen CLI arayüzü
-   Blue Team / SOC / DFIR odaklı sistem promptu
-   Yerel model üretiminde cevap uzunluğu ve tekrarları sınırlandırmaya
    yönelik kontroller

## Mimari

Uygulama; doküman işleme, depolama, retrieval, cevap üretimi ve
kullanıcı arayüzü katmanlarını ayrı Python modüllerinde tutar.

``` text
Siber Güvenlik Dokümanları
          |
          v
       Chunking
          |
          v
  Doküman Embedding'leri
          |
          v
   SQLite knowledge.db
          |
          +-----------------------------+
                                        |
Kullanıcı Sorusu                        |
       |                                |
       v                                |
Soru Embedding'i                        |
       |                                |
       v                                |
Cosine Similarity <---------------------+
       |
       v
En İlgili Top-K Chunk
       |
       v
Context Oluşturma
       |
       v
Yerel Chat Modeli
       |
       v
Kaynağa Dayalı Cevap + Kaynaklar
```

Özet RAG akışı:

``` text
Dokümanlar → Chunking → Embeddings → SQLite
→ Kullanıcı Sorusu → Query Embedding
→ Cosine Similarity → Top-K Context
→ Yerel LLM → Kaynağa Dayalı Cevap + Kaynaklar
```

## RAG Pipeline

### 1. Dokümanların İşlenmesi

`ingest.py`, `documents/` klasöründeki `.txt` ve `.md` dosyalarını okur.
Dokümanlar yaklaşık 150 kelimelik parçalara ayrılır. Daha sonra her
chunk için `qwen3-embedding-0.6b` modeliyle embedding oluşturulur.

Mevcut siber güvenlik bilgi tabanında 10 dokümandan toplam 26 chunk
oluşturulmaktadır.

### 2. Verilerin Saklanması

`database.py`, her chunk için aşağıdaki bilgileri SQLite veritabanında
saklar:

-   kaynak dosya adı
-   chunk metni
-   embedding vektörü

Standart SQLite doğrudan vector veri tipi sağlamadığı için embedding
değerleri JSON formatında saklanır.

Veritabanı:

``` text
data/knowledge.db
```

konumunda tutulur.

`ingest.py` yeniden çalıştırıldığında mevcut chunk kayıtları
temizlenerek `documents/` klasörünün güncel içeriğine göre bilgi tabanı
yeniden oluşturulur.

### 3. Retrieval

Kullanıcı bir soru gönderdiğinde `retrieval.py` şu işlemleri
gerçekleştirir:

1.  Sorunun embedding'ini, dokümanlarda kullanılan aynı embedding
    modeliyle oluşturur.
2.  SQLite'ta saklanan chunk ve embedding'leri yükler.
3.  Soru vektörü ile her chunk vektörü arasındaki cosine similarity
    değerini hesaplar.
4.  Sonuçları similarity skoruna göre sıralar.
5.  En yüksek skora sahip üç chunk'ı döndürür.

Doküman ve kullanıcı sorularının aynı embedding modeliyle işlenmesi,
vektörlerin aynı anlam uzayında karşılaştırılabilmesi açısından
önemlidir.

### 4. Bağlamsal Follow-up Soruları

`rag.py`, açık biçimde önceki konuşmaya referans veren sorular için
hafif bir contextual retrieval mekanizması içerir.

Örneğin:

``` text
SOC nedir?
```

bağımsız bir soru olarak değerlendirilir.

Buna karşılık:

``` text
Peki Event ID 22?
```

gibi bir soru, retrieval sorgusunu daha anlamlı hâle getirmek için
önceki kullanıcı mesajından yararlanabilir.

Bu yaklaşım, konuşma geçmişini yeni bir bilgi kaynağı olarak kullanmak
yerine yalnızca referansların anlaşılmasına yardımcı olur.

### 5. Kaynağa Dayalı Cevap Üretimi

Retrieval sonucunda bulunan chunk'lar etiketli bir context bloğuna
dönüştürülerek yerel chat modeline gönderilir. CyberRAG sistem promptu
modelden:

-   olgusal cevaplarını getirilen context'e dayandırmasını,
-   bilgi dokümanlarda yoksa bunu belirtmesini,
-   kısa ve anlaşılır cevap vermesini,
-   savunma odaklı siber güvenlik perspektifini korumasını,
-   soruya göre Türkçe veya İngilizce cevap vermesini,
-   yerleşik teknik siber güvenlik terimlerini gereksiz yere
    çevirmemesini,
-   konuşma geçmişini yalnızca follow-up referanslarını anlamak amacıyla
    kullanmasını

ister.

Güncel sohbet modeli:

``` text
qwen2.5-7b
```

Güncel embedding modeli:

``` text
qwen3-embedding-0.6b
```

## Proje Dosya Yapısı

``` text
files/
├── app.py
├── rag.py
├── retrieval.py
├── ingest.py
├── database.py
├── main.py
├── test_setup.py
├── requirements.txt
├── TEST_PLAN.md
├── TEST_PLAN_general_rag.md
├── documents/
│   ├── dfir_fundamentals.txt
│   ├── incident_response.txt
│   ├── malware_analysis_basics.txt
│   ├── mitre_attack_basics.txt
│   ├── network_traffic_analysis.txt
│   ├── phishing_analysis.txt
│   ├── privilege_escalation_detection.txt
│   ├── siem_log_analysis.txt
│   ├── soc_fundamentals.txt
│   └── sysmon_events.txt
└── data/
    └── knowledge.db
```

### Ana Dosyaların Görevleri

  -----------------------------------------------------------------------
  Dosya                               Görevi
  ----------------------------------- -----------------------------------
  `app.py`                            Streamlit web arayüzü, sohbetler,
                                      New Chat, kaynaklar, retrieval
                                      detayları ve loading durumu

  `rag.py`                            RAG akışı, prompt oluşturma, dil
                                      yönetimi, follow-up context ve
                                      yerel LLM ile cevap üretimi

  `retrieval.py`                      Query embedding, cosine similarity
                                      ve Top-K sıralaması

  `ingest.py`                         Doküman okuma, chunking, embedding
                                      oluşturma ve bilgi tabanını yeniden
                                      oluşturma

  `database.py`                       SQLite şeması ve chunk/embedding
                                      kayıt işlemleri

  `main.py`                           Komut satırı arayüzü ve isteğe
                                      bağlı retrieval debug çıktısı

  `test_setup.py`                     Foundry Local ortam/model kontrolü
  -----------------------------------------------------------------------

## Kullanılan Teknolojiler

-   Python
-   Microsoft Foundry Local
-   Foundry Local WinML SDK
-   OpenAI uyumlu Foundry Local model istemcileri
-   Streamlit
-   SQLite
-   Cosine Similarity
-   Yerel embedding ve chat modelleri

Windows ortamında kullanılan temel bağımlılık:

``` text
foundry-local-sdk-winml
```

Projede ayrıca:

``` text
openai
streamlit
```

paketleri kullanılmaktadır.

## Bilgi Tabanı

Mevcut bilgi tabanı savunma odaklı 10 siber güvenlik dokümanından
oluşmaktadır:

  --------------------------------------------------------------------------
  Doküman                                Konu
  -------------------------------------- -----------------------------------
  `soc_fundamentals.txt`                 SOC amacı, roller ve temel iş akışı

  `siem_log_analysis.txt`                SIEM ve log analizi temelleri

  `sysmon_events.txt`                    Event ID 1, 3 ve 22 dahil önemli
                                         Sysmon olayları

  `incident_response.txt`                Olay müdahalesi yaşam döngüsü

  `dfir_fundamentals.txt`                Dijital adli analiz ve olay
                                         müdahalesi temelleri

  `mitre_attack_basics.txt`              MITRE ATT&CK temelleri

  `phishing_analysis.txt`                Savunma odaklı phishing analizi

  `malware_analysis_basics.txt`          Statik ve dinamik malware analizi
                                         temelleri

  `network_traffic_analysis.txt`         PCAP, flow verisi ve savunma odaklı
                                         ağ analizi

  `privilege_escalation_detection.txt`   Privilege escalation tespit
                                         kavramları
  --------------------------------------------------------------------------

Bilgi tabanı özellikle küçük ve alan odaklı tutulmuştur. CyberRAG genel
amaçlı bir internet chatbotu değildir; cevaplarını yerel dokümanlarda
bulunan bilgilere dayandırmayı hedefler.

## Kurulum

Proje Windows ortamı için yapılandırılmıştır.

Proje klasöründe Command Prompt veya PowerShell açın. Mevcut sanal
ortamı etkinleştirmek için:

``` bat
.venv\Scripts\activate
```

Bağımlılıkları kurmak için:

``` bat
pip install -r requirements.txt
```

## Model Yapılandırması

CyberRAG güncel olarak şu modelleri kullanır:

``` text
Chat Model:      qwen2.5-7b
Embedding Model: qwen3-embedding-0.6b
```

Model yönetimi `rag.py` içinde `FoundryLocalManager` üzerinden
gerçekleştirilir. Gerektiğinde Foundry Local seçilen modeli indirir ve
ardından yerel olarak yükler.

Streamlit uygulamasında modeller `st.cache_resource` ile cache'e alınır.
Bu nedenle New Chat oluşturmak veya sohbetler arasında geçiş yapmak
modellerin her seferinde yeniden yüklenmesini gerektirmez.

## Bilgi Tabanının Oluşturulması

Kaynak `.txt` veya `.md` dokümanlarını:

``` text
documents/
```

klasörüne yerleştirin.

Daha sonra:

``` bat
python ingest.py
```

komutunu çalıştırın.

Ingestion süreci:

1.  dokümanları bulur,
2.  dokümanları chunk'lara ayırır,
3.  embedding'leri oluşturur,
4.  önceki chunk kayıtlarını temizler,
5.  yeni chunk ve embedding'leri `data/knowledge.db` içine kaydeder.

Mevcut 10 siber güvenlik dokümanı ile 1024 boyutlu embedding'lere sahip
toplam 26 chunk oluşturulmaktadır.

`documents/` içeriği değiştirildiğinde ingestion işlemi yeniden
çalıştırılmalıdır.

## Streamlit Uygulamasını Çalıştırma

Sanal ortamı etkinleştirdikten sonra:

``` bat
streamlit run app.py
```

komutunu çalıştırın.

Streamlit uygulaması normalde tarayıcıda:

``` text
http://localhost:8501
```

adresinde açılır.

Web arayüzünde:

-   soru giriş alanı,
-   yerel cevap üretimi,
-   Retrieved Sources,
-   similarity skorlarını içeren Retrieval Details,
-   birden fazla sohbet,
-   New Chat,
-   System Configuration,
-   cevap oluşturulurken küçük bir loading göstergesi

bulunmaktadır.

## CLI ile Çalıştırma

CyberRAG komut satırı üzerinden de kullanılabilir.

Normal mod:

``` bat
python main.py
```

Debug modu:

``` bat
python main.py --debug
```

Debug modunda cevap üretilmeden önce retrieval sonucunda getirilen
chunk'lar, similarity skorları ve kaynak dosya adları görüntülenir.
Böylece sistemin yalnızca LLM'e soru göndermediği, gerçekten retrieval
gerçekleştirdiği gözlemlenebilir.

CLI'dan çıkmak için:

``` text
quit
```

veya:

``` text
exit
```

yazılabilir.

## Örnek Kullanım

### Bağımsız soru

``` text
SOC nedir?
```

Beklenen davranış: `soc_fundamentals.txt` başta olmak üzere SOC ile
ilgili chunk'ların getirilmesi ve Türkçe cevap oluşturulması.

### Sysmon sorusu

``` text
Sysmon Event ID 3 neyi gösterir?
```

Beklenen davranış: `sysmon_events.txt` dokümanının getirilmesi ve Event
ID 3'ün network connection olayını kaydettiğinin açıklanması.

### Follow-up soru

``` text
Peki Event ID 22?
```

Konuşma bağlamı bunun Sysmon ile ilgili bir devam sorusu olduğunu
anlamaya yardımcı olur; olgusal cevap yine retrieval ile getirilen
doküman içeriğine dayanır.

Ardından:

``` text
Bunların farkı nedir?
```

sorusu ile daha önce konuşulan Sysmon Event ID'leri karşılaştırılabilir.

### İngilizce soru

``` text
What does Sysmon Event ID 3 show?
```

CyberRAG aynı yerel bilgi tabanını kullanarak İngilizce cevap da
üretebilir.

## Testler

Geliştirme sürecinde sistem aşağıdaki davranışlar açısından test
edilmiştir:

-   dokümanda açık cevabı bulunan sorular,
-   cevabı bilgi tabanında bulunmayan sorular,
-   genel/belirsiz sorular,
-   boş CLI input,
-   ardışık sorular,
-   `quit` / `exit` ile temiz çıkış,
-   retrieval sıralaması ve similarity skorları,
-   kaynak dosya gösterimi,
-   Türkçe ve İngilizce sorular,
-   açık follow-up soruları,
-   New Chat ve sohbetler arasında geçiş.

Örnek retrieval testi:

``` text
What does Sysmon Event ID 3 show?
```

Beklenen en ilgili kaynak:

``` text
sysmon_events.txt
```

Grounding davranışını test etmek için bilgi tabanında bulunmayan bir
bilgi sorularak CyberRAG'in değer uydurmaması kontrol edilebilir.

## Sınırlamalar

CyberRAG eğitim amaçlı yerel bir RAG prototipidir ve bazı sınırlamalara
sahiptir:

-   Bilgi tabanı yalnızca `documents/` içindeki dokümanlarla sınırlıdır.
-   Retrieval, özel bir vector database yerine tüm chunk'lar üzerinde
    brute-force cosine similarity hesaplar.
-   Embedding'ler SQLite içinde JSON metni olarak tutulur; bu küçük
    proje için uygundur ancak büyük ölçekli vector search için
    tasarlanmamıştır.
-   Top-K retrieval için şu anda katı bir similarity threshold
    kullanılmadığından, bilgi tabanında gerçek cevabı olmayan sorular
    için de en yakın chunk'lar dönebilir.
-   Retrieved Sources, retrieval tarafından getirilen dosyaları
    gösterir; listelenen her kaynağın final cevabın her cümlesine eşit
    katkı sağladığı anlamına gelmez.
-   Follow-up çözümleme, ayrı bir query-rewriting modeli yerine hafif ve
    deterministik kurallar kullanır.
-   Yerel model kalitesi ve cevap süresi kullanılan modele ve bilgisayar
    donanımına bağlıdır.
-   Türkçe cevap kalitesi de kullanılan yerel chat modeline bağlıdır.
-   Uygulama canlı threat intelligence, harici SIEM sistemleri veya
    internet kaynaklarından bilgi çekmez.
-   Sistem savunma amaçlı bilgi desteği için tasarlanmıştır; otonom
    incident response veya offensive security aracı değildir.

## Gelecekte Yapılabilecek Geliştirmeler

-   Düşük güvenli retrieval sonuçları için similarity threshold
    eklenmesi
-   Daha büyük bilgi tabanlarında chunk embedding'lerinin bellekte
    cache'lenmesi
-   Daha gelişmiş conversational query rewriting
-   Doküman metadata'ları ve daha ayrıntılı kaynak gösterimi
-   PDF ve ek doküman formatlarının desteklenmesi
-   Kuruma özel daha geniş siber güvenlik bilgi tabanlarının
    kullanılması
-   Retrieval kalitesi ve grounded cevap doğruluğu için ölçülebilir
    değerlendirme metrikleri
-   Çok dilli model performansının daha sistematik test edilmesi
-   Arayüzden model seçimi
-   Daha kapsamlı siber güvenlik regression testleri
-   Local-first mimari korunarak savunma amaçlı veri kaynaklarıyla
    entegrasyon

## Projenin Amacı

CyberRAG, küçük ölçekli ve tamamen yerel bir RAG sisteminin uçtan uca
çalışma mantığını göstermeyi amaçlamaktadır:

1.  alan odaklı dokümanların hazırlanması,
2.  dokümanların chunk'lara ayrılması,
3.  embedding oluşturulması ve saklanması,
4.  kullanıcı sorusuna anlamsal olarak en yakın context'in bulunması,
5.  context'in yerel LLM'e verilmesi,
6.  kaynaklara dayalı cevap oluşturulması,
7.  sistemin hem CLI hem de web arayüzü üzerinden kullanılabilmesi.

Projenin amacı genel amaçlı bir chatbot geliştirmek değil; belirli bir
siber güvenlik bilgi alanı üzerinde çalışan, açıklanabilir ve yerel bir
RAG mimarisini uygulamalı olarak göstermektir.
