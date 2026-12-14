package com.turiz.app

import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.ListView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import org.json.JSONArray
import java.util.zip.GZIPInputStream

/**
 * Lista os lugares exportados pelo Turiz (assets/lugares_front.json.gz).
 * Esquema posicional (exportar_front.py):
 * [id, tipo, nome, "Categoria|slug", lat, lng, endereco, bairro, horario, telefone, site, tem_foto_real, score]
 */
data class Lugar(
    val nome: String,
    val categoria: String,
    val bairro: String,
    val endereco: String,
    val horario: String,
    val telefone: String,
    val site: String,
) {
    fun linha(): String {
        val partes = listOf(bairro, categoria).filter { it.isNotBlank() }
        return if (partes.isEmpty()) nome else "$nome\n${partes.joinToString(" · ")}"
    }
}

class MainActivity : AppCompatActivity() {

    private lateinit var status: TextView
    private lateinit var lista: ListView
    private lateinit var busca: EditText
    private lateinit var adaptador: ArrayAdapter<String>
    private var todos: List<Lugar> = emptyList()
    private var mostrados: List<Lugar> = emptyList()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        status = findViewById(R.id.status)
        lista = findViewById(R.id.lista)
        busca = findViewById(R.id.busca)

        adaptador = ArrayAdapter(this, android.R.layout.simple_list_item_1, mutableListOf())
        lista.adapter = adaptador
        lista.setOnItemClickListener { _, _, posicao, _ ->
            val lugar = mostrados[posicao]
            status.text = listOf(lugar.nome, lugar.endereco, lugar.horario, lugar.telefone, lugar.site)
                .filter { it.isNotBlank() }
                .joinToString("\n")
        }

        busca.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
            override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) = filtrar(s?.toString().orEmpty())
            override fun afterTextChanged(s: Editable?) {}
        })

        Thread {
            val lidos = carregar()
            runOnUiThread {
                todos = lidos
                status.text = "${lidos.size} lugares"
                filtrar(busca.text.toString())
            }
        }.start()
    }

    private fun carregar(): List<Lugar> {
        val texto = GZIPInputStream(assets.open("lugares_front.json.gz")).bufferedReader(Charsets.UTF_8).use { it.readText() }
        val linhas = JSONArray(texto)
        val saida = ArrayList<Lugar>(linhas.length())
        for (i in 0 until linhas.length()) {
            val r = linhas.getJSONArray(i)
            saida.add(
                Lugar(
                    nome = r.optString(2),
                    categoria = r.optString(3).substringBefore('|'),
                    bairro = r.optString(7),
                    endereco = r.optString(6),
                    horario = r.optString(8),
                    telefone = r.optString(9),
                    site = r.optString(10),
                )
            )
        }
        return saida
    }

    private fun filtrar(termo: String) {
        val t = termo.trim().lowercase()
        mostrados = if (t.isEmpty()) todos.take(500)
        else todos.asSequence()
            .filter { it.nome.lowercase().contains(t) || it.bairro.lowercase().contains(t) }
            .take(500).toList()
        adaptador.clear()
        adaptador.addAll(mostrados.map { it.linha() })
        adaptador.notifyDataSetChanged()
    }
}
