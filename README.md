# Robotic Arm Controller & Motion Sequencer

Aplicação desktop em Python (**CustomTkinter**) integrada ao **Arduino** via comunicação serial (`115200` baud) para controle manual de um braço robótico de 4 eixos/servomotores, gravação e reprodução de sequências (macros) com posições absolutas, limites configuráveis por eixo, suavização de movimentos no firmware e confirmação de execução (`DONE:`).

## Funcionalidades

* **Controle manual em tempo real:** Movimentação via teclado (`W`, `A`, `S`, `D` e setas direcionais) ou botões na interface, com destaque visual, indicador de entrada ativa e passo angular configurável (`1°`, `2°`, `3°`, `5°`).
* **Limites por servomotor (`0°–180°`):** Definição de ângulos mínimos e máximos (`Min` / `Max`) por eixo na interface, botão de faixa livre `0–180° Free` e sincronização com o Arduino via comando `BOUNDS:`.
* **Gravador e sequenciador de macros (`Motion Recorder & Sequencer`):** Gravação de passos com intervalo de tempo (`delay_ms`), ângulos iniciais (`start_angles`) e ângulos dos passos (`angles`), permitindo buscar, renomear, excluir, executar em loop fixo ou contínuo e gerenciar arquivos `.json` (`New File`, `Open File...`, `Save As...` e menu `File`).
* **Reprodução absoluta com posição inicial e suavização no Arduino:** Ao iniciar ou repetir um loop, o sistema envia `start_angles` via `SET_ANGLES:`, percorre os passos na ordem gravada com posições absolutas, suaviza saltos maiores que `SMOOTH_JUMP_THRESHOLD` direto no firmware e processa retornos `ANGLES:` e confirmações `DONE:`.
* **Escala da interface:** Ajuste de escala visual (`90%`, `100%`, `115%`, `130%`) diretamente pelo menu superior `Scale`.

## Estrutura do projeto

```text
.
├── robotic_arm.py          # Janela principal (Motion Controller), serial, gravação e playback
├── sequencer_window.py     # Janela secundária (Motion Recorder & Sequencer)
├── motion_store.py         # Gerenciamento e persistência das sequências em JSON
├── config.py               # Constantes, pinos/limites padrão dos servos e escalas
├── serial_connection.py    # Gerenciamento de portas seriais e conexão com o Arduino
├── requirements.txt        # Dependências Python do projeto
├── motions.json            # Arquivo padrão de sequências gravadas (gerado/usado em runtime)
├── icons/                  # Ícones utilizados na interface
│   ├── usb_off.png
│   ├── usb.png
│   ├── settings.png
│   ├── end_effector.png
│   ├── rotate.png
│   ├── forward.png
│   ├── backward.png
│   ├── left.png
│   └── right.png
└── arduino/                # Sketch (.ino) enviado para a placa Arduino
    └── robotic_arm.ino
```

## Hardware e ligações padrão

* **Servo 0 (`open_close` — Garra `A/D`):** Pino `3`
* **Servo 1 (`up_down` — Subir/Descer `W/S`):** Pino `5`
* **Servo 2 (`left_right` — Base `Left/Right`):** Pino `6`
* **Servo 3 (`forward_backward` — Alcance `Up/Down`):** Pino `9`
* **Alimentação:** Utilize fonte externa compatível com os servomotores e interligue o **GND** da fonte, dos servos e do Arduino.

## Protocolo serial (`115200` baud)

* **Python -> Arduino:**
  * `<KEY>:<STEP>:` — Movimento incremental no eixo mapeado (`W`, `S`, `A`, `D`, `UP`, `DOWN`, `LEFT`, `RIGHT`).
  * `SET_ANGLES:a0,a1,a2,a3:` — Define ângulos absolutos para os 4 eixos (com suavização no Arduino quando o maior salto excede `SMOOTH_JUMP_THRESHOLD`).
  * `BOUNDS:min0,max0,min1,max1,min2,max2,min3,max3:` — Atualiza os limites mínimos e máximos de cada eixo.
* **Arduino -> Python:**
  * `ANGLES:a0,a1,a2,a3\n` — Informa os ângulos atuais dos 4 eixos para atualizar valores e barras de progresso.
  * `DONE:<TAG>\n` — Confirma a conclusão do comando/estado (`BOOT`, `BOUNDS`, `SET_ANGLES`, `STEP`).

## Instalação e execução

### 1. Criar e ativar um ambiente virtual (`venv`)

Certifique-se de ter o Python 3 instalado e, na pasta raiz do projeto, crie o ambiente virtual:

```bash
python -m venv .venv
```

Ative o ambiente virtual:

* **Windows (PowerShell):**
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
* **Windows (CMD):**
  ```cmd
  .\.venv\Scripts\activate.bat
  ```
* **Linux / macOS:**
  ```bash
  source .venv/bin/activate
  ```

### 2. Instalar dependências Python

Com o ambiente virtual ativado, instale as dependências listadas no `requirements.txt`:

```bash
pip install -r requirements.txt
```

### 3. Gravar o firmware no Arduino

1. Abra o sketch `.ino` na **Arduino IDE**.
2. Selecione a placa e a porta serial correspondente.
3. Faça o upload do código configurado para `115200` baud.

### 4. Iniciar a aplicação

Com o ambiente virtual ativado e a porta serial do Arduino disponível, execute:

```bash
python robotic_arm.py
```

1. Selecione a porta do Arduino no seletor **ARDUINO CONTROLS** e aguarde o status **Connected**.
2. Use o teclado ou os botões para movimentar o braço.
3. Abra o **Motion Recorder & Sequencer** para gravar, salvar e reproduzir sequências.

## Cuidados mecânicos e térmicos

* Servomotores hobby comuns de 3 fios não possuem leitura real de posição nem sensor de torque/esforço no código. Se a garra agarrar um objeto antes de atingir o ângulo limite, o motor pode continuar tentando alcançar o alvo, aumentando o consumo de corrente, o aquecimento e o desgaste mecânico.
* Ajuste os limites `Min` e `Max` de cada eixo de acordo com a montagem física e evite manter a garra forçada contra objetos ou batentes por longos períodos.
