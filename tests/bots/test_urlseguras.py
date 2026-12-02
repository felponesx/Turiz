from bots.urlseguras import limpar_url


def test_remove_token_do_firebase_e_mantem_o_resto():
    url = "https://firebasestorage.googleapis.com/v0/b/x.appspot.com/o/a%2Fb.jpeg?alt=media&token=abc-123"
    assert limpar_url(url) == "https://firebasestorage.googleapis.com/v0/b/x.appspot.com/o/a%2Fb.jpeg?alt=media"


def test_remove_assinaturas_s3_e_gcs():
    assert "X-Amz" not in limpar_url("https://b.s3.amazonaws.com/f.jpg?X-Amz-Signature=zz&X-Amz-Credential=y&w=300")
    assert limpar_url("https://b.s3.amazonaws.com/f.jpg?X-Amz-Signature=zz&w=300") == "https://b.s3.amazonaws.com/f.jpg?w=300"


def test_url_sem_query_fica_igual():
    assert limpar_url("https://ex.com/a.jpg") == "https://ex.com/a.jpg"
    assert limpar_url("") == ""
