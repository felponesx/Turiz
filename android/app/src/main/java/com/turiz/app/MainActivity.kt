package com.turiz.app

import android.os.Bundle
import android.text.Editable
import android.text.TextWatcher
import android.util.JsonReader
import android.widget.ArrayAdapter
import android.widget.EditText
import android.widget.ListView
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import java.io.InputStreamReader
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

        adaptador = ArrayAdapter(this, android.R.layout.simple_list_item_1, ArrayList<String>())
        lista.adapter = adaptador
        lista.setOnItemClickListener { _, _, posicao, _ ->
            val lugar = mostrados.getOrNull(posicao) ?: return@setOnItemClickListener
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
            try {
                val lidos = carregar()
                runOnUiThread {
                    todos = lidos
                    status.text = "${lidos.size} lugares"
                    filtrar(busca.text.toString())
                }
            } catch (e: Exception) {
                runOnUiThread { status.text = "Erro ao carregar os lugares: ${e.message}" }
            }
        }.start()
    }

    private fun texto(json: JsonReader): String =
        if (json.peek() == JsonReader.Token.NULL) {
            json.nextNull(); ""
        } else {
            when (json.peek()) {
                JsonReader.Token.STRING -> json.nextString()
                JsonReader.Token.NUMBER -> json.nextString()
                else -> { json.skipValue(); "" }
            }
        }

    private fun carregar(): List<Lugar> {
        val saida = ArrayList<Lugar>(170000)
        GZIPInputStream(assets.open("lugares_front.json.gz")).use { fluxo ->
            JsonReader(InputStreamReader(fluxo, Charsets.UTF_8)).use { json ->
                json.beginArray()
                while (json.hasNext()) {
                    json.beginArray()
                    var nome = ""; var categoria = ""; var endereco = ""; var bairro = ""
                    var horario = ""; var telefone = ""; var site = ""
                    var posicao = 0
                    while (json.hasNext()) {
                        when (posicao) {
                            2 -> nome = texto(json)
                            3 -> categoria = texto(json).substringBefore('|')
                            6 -> endereco = texto(json)
                            7 -> bairro = texto(json)
                            8 -> horario = texto(json)
                            9 -> telefone = texto(json)
                            10 -> site = texto(json)
                            else -> json.skipValue()
                        }
                        posicao++
                    }
                    json.endArray()
                    saida.add(Lugar(nome, categoria, bairro, endereco, horario, telefone, site))
                }
                json.endArray()
            }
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
