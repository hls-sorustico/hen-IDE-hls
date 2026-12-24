"""Interactive process that emits asynchronous output while awaiting stdin."""

import time


for pergunta in range(1, 4):
    print(f"[probe] pronto para a resposta {pergunta}", flush=True)
    for sequencia in range(8):
        print(
            f"[probe] saída assíncrona {pergunta}.{sequencia}",
            flush=True,
        )
        time.sleep(0.15)
    resposta = input(f"Resposta {pergunta}> ")
    print(f"[probe] recebido: {resposta!r}", flush=True)
