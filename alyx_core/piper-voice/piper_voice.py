import os
os.environ["PULSE_SERVER"] = "unix:/run/user/1000/pulse/native"
import wave
from piper import PiperVoice

voice = PiperVoice.load("ru_RU-irina-medium.onnx")
with wave.open("test.wav", "wb") as wav_file:
    voice.synthesize_wav("Доброе утро Руслан, я Аликс, узнаешь мой голос?", wav_file)
