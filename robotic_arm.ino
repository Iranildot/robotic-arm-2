#include <Servo.h>

constexpr uint8_t OPEN_CLOSE_PIN = 3;
constexpr uint8_t UP_DOWN_PIN = 5;
constexpr uint8_t LEFT_RIGHT_PIN = 6;
constexpr uint8_t FORWARD_BACKWARD_PIN = 9;

constexpr unsigned long SERIAL_BAUD = 115200;
constexpr unsigned long TOKEN_TIMEOUT_MS = 50;
constexpr int SMOOTH_JUMP_THRESHOLD = 12;
constexpr int SMOOTH_STEP_DELAY_MS = 18;

enum AxisId : uint8_t {
  AXIS_OPEN_CLOSE = 0,
  AXIS_UP_DOWN,
  AXIS_LEFT_RIGHT,
  AXIS_FORWARD_BACKWARD,
  AXIS_COUNT
};

struct ServoAxis {
  Servo servo;
  uint8_t pin;
  int angle;
  int minAngle;
  int maxAngle;
};

struct CommandMap {
  const char* key;
  AxisId axis;
  int dir;
};

// Inicia com faixa livre de 0 a 180; a interface Python pode atualizar a qualquer momento
ServoAxis axes[AXIS_COUNT] = {
  { Servo(), OPEN_CLOSE_PIN,       90, 0, 180 },
  { Servo(), UP_DOWN_PIN,          90, 0, 180 },
  { Servo(), LEFT_RIGHT_PIN,       90, 0, 180 },
  { Servo(), FORWARD_BACKWARD_PIN, 90, 0, 180 }
};

const CommandMap commands[] = {
  { "W",     AXIS_UP_DOWN,          +1 },
  { "S",     AXIS_UP_DOWN,          -1 },
  { "A",     AXIS_OPEN_CLOSE,       -1 },
  { "D",     AXIS_OPEN_CLOSE,       +1 },
  { "UP",    AXIS_FORWARD_BACKWARD, +1 },
  { "DOWN",  AXIS_FORWARD_BACKWARD, -1 },
  { "LEFT",  AXIS_LEFT_RIGHT,       +1 },
  { "RIGHT", AXIS_LEFT_RIGHT,       -1 }
};

constexpr size_t COMMAND_COUNT = sizeof(commands) / sizeof(commands[0]);

void sendAnglesState() {
  Serial.print("ANGLES:");
  for (uint8_t i = 0; i < AXIS_COUNT; i++) {
    Serial.print(axes[i].angle);
    if (i < AXIS_COUNT - 1) {
      Serial.print(',');
    }
  }
  Serial.print('\n');
}

void sendDone(const char* tag) {
  Serial.print("DONE:");
  Serial.print(tag);
  Serial.print('\n');
}

void applyBoundsPayload(const char* payload) {
  int vals[AXIS_COUNT * 2];
  int count = 0;

  char copy[64];
  strncpy(copy, payload, sizeof(copy) - 1);
  copy[sizeof(copy) - 1] = '\0';

  char* tok = strtok(copy, ",");
  while (tok != nullptr && count < AXIS_COUNT * 2) {
    vals[count++] = atoi(tok);
    tok = strtok(nullptr, ",");
  }

  if (count != AXIS_COUNT * 2) {
    return;
  }

  for (uint8_t i = 0; i < AXIS_COUNT; i++) {
    int minA = vals[i * 2];
    int maxA = vals[i * 2 + 1];

    if (minA < 0) minA = 0;
    if (maxA > 180) maxA = 180;
    if (minA > maxA) {
      int tmp = minA;
      minA = maxA;
      maxA = tmp;
    }

    axes[i].minAngle = minA;
    axes[i].maxAngle = maxA;

    int clamped = axes[i].angle;
    if (clamped < axes[i].minAngle) clamped = axes[i].minAngle;
    if (clamped > axes[i].maxAngle) clamped = axes[i].maxAngle;

    if (clamped != axes[i].angle) {
      axes[i].angle = clamped;
      axes[i].servo.write(axes[i].angle);
    }
  }

  sendAnglesState();
  sendDone("BOUNDS");
}

void applyAnglesPayload(const char* payload) {
  int vals[AXIS_COUNT];
  int count = 0;

  char copy[48];
  strncpy(copy, payload, sizeof(copy) - 1);
  copy[sizeof(copy) - 1] = '\0';

  char* tok = strtok(copy, ",");
  while (tok != nullptr && count < AXIS_COUNT) {
    vals[count++] = atoi(tok);
    tok = strtok(nullptr, ",");
  }

  if (count != AXIS_COUNT) {
    return;
  }

  int targets[AXIS_COUNT];
  int maxDiff = 0;

  for (uint8_t i = 0; i < AXIS_COUNT; i++) {
    int target = vals[i];
    if (target < axes[i].minAngle) target = axes[i].minAngle;
    if (target > axes[i].maxAngle) target = axes[i].maxAngle;
    targets[i] = target;

    int diff = abs(targets[i] - axes[i].angle);
    if (diff > maxDiff) {
      maxDiff = diff;
    }
  }

  // Suaviza saltos grandes direto no firmware para evitar trancos
  if (maxDiff > SMOOTH_JUMP_THRESHOLD) {
    int steps = (maxDiff + 1) / 2;
    for (int s = 1; s <= steps; s++) {
      for (uint8_t i = 0; i < AXIS_COUNT; i++) {
        long nextVal = static_cast<long>(axes[i].angle) +
                       (static_cast<long>(targets[i] - axes[i].angle) * s) / steps;
        axes[i].servo.write(static_cast<int>(nextVal));
      }
      delay(SMOOTH_STEP_DELAY_MS);
    }
  }

  for (uint8_t i = 0; i < AXIS_COUNT; i++) {
    axes[i].angle = targets[i];
    axes[i].servo.write(axes[i].angle);
  }

  sendAnglesState();
  sendDone("SET_ANGLES");
}

void applyStep(AxisId id, int delta) {
  ServoAxis& ax = axes[id];
  int nextAngle = ax.angle + delta;

  if (nextAngle < ax.minAngle) nextAngle = ax.minAngle;
  if (nextAngle > ax.maxAngle) nextAngle = ax.maxAngle;

  if (nextAngle != ax.angle) {
    ax.angle = nextAngle;
    ax.servo.write(ax.angle);
  }

  sendAnglesState();
  sendDone("STEP");
}

void processCommand(const char* key, const char* arg) {
  if (strcmp(key, "BOUNDS") == 0) {
    applyBoundsPayload(arg);
    return;
  }

  if (strcmp(key, "SET_ANGLES") == 0) {
    applyAnglesPayload(arg);
    return;
  }

  int step = atoi(arg);
  if (step < 0) step = -step;

  for (size_t i = 0; i < COMMAND_COUNT; i++) {
    if (strcmp(key, commands[i].key) == 0) {
      applyStep(commands[i].axis, commands[i].dir * step);
      return;
    }
  }
}

bool readTokenUntilColon(char* buf, size_t maxLen) {
  size_t idx = 0;
  unsigned long start = millis();

  while (millis() - start < TOKEN_TIMEOUT_MS) {
    while (Serial.available() > 0) {
      char c = static_cast<char>(Serial.read());

      if (c == '\r' || c == '\n') {
        if (idx == 0) {
          start = millis();
          continue;
        }
      }

      if (c == ':') {
        buf[idx] = '\0';
        return true;
      }

      if (idx < maxLen - 1) {
        buf[idx++] = c;
      }
      start = millis();
    }
  }

  buf[0] = '\0';
  return false;
}

void setup() {
  Serial.begin(SERIAL_BAUD);

  // Define o pulso inicial antes de anexar o pino para reduzir pulo na ativação
  for (uint8_t i = 0; i < AXIS_COUNT; i++) {
    axes[i].servo.write(axes[i].angle);
    axes[i].servo.attach(axes[i].pin);
  }

  sendAnglesState();
  sendDone("BOOT");
}

void loop() {
  if (Serial.available() > 0) {
    char keyBuf[16];
    char argBuf[48];

    if (readTokenUntilColon(keyBuf, sizeof(keyBuf)) &&
        readTokenUntilColon(argBuf, sizeof(argBuf))) {
      processCommand(keyBuf, argBuf);
    }
  }
}
