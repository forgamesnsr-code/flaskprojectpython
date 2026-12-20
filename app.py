import plotly
from flask import Flask, render_template
from markupsafe import Markup
import pandas as pd
import json
from plotly.utils import PlotlyJSONEncoder
import influxdb_client
import plotly.express as px
import plotly.graph_objects as go

app = Flask(__name__)

bucket = "mydb"
org = "Groupofarmy"
token = "CynIpY6MPBamSfCjGZ0ske5IjuUXLRZQEMBbdHJoHDWCuvdy_blrY3aOo7EYDi4cJvxg2SgPGlx_FpObKMze8A=="
url = "http://localhost:8086"

client = influxdb_client.InfluxDBClient(
    url=url,
    token=token,
    org=org
)

# Создание экземпляра API запросов для выполнения запросов
query_api = client.query_api()

def get_dataframe_from_influx_fallback():
    # Инициализируем пустой DataFrame
    df = pd.DataFrame(columns=['time', 'field', 'value'])
    
    try:
        query = open('reqwest.flux').read()
        tables = query_api.query(query, org=org)
        all_records = []
        for table in tables:
            for record in table.records:
                all_records.append({
                    'time': record.get_time(),
                    'field': record.values.get("_field"),
                    'value': record.get_value()
                })

        df = pd.DataFrame(all_records)
        
        if not df.empty:
            print(f"Получено {len(df)} записей из InfluxDB")
            print(df.head())
        else:
            print("Данные из InfluxDB получены, но DataFrame пуст")
            
    except FileNotFoundError:
        print("Ошибка: Файл 'reqwest.flux' не найден")
        
    except Exception as e:
        print(f"Ошибка при работе с InfluxDB: {e}")
        # Создаем тестовые данные для отладки
        import datetime
        import numpy as np
        
        dates = pd.date_range(
            start='2025-11-11T01:31:00', 
            end='2025-11-11T01:40:30', 
            periods=100
        )
        df = pd.DataFrame({
            'time': dates,
            'field': np.random.choice(['sensordata', 'mlp', 'sgd', 'xgb'], 100),
            'value': np.random.randn(100) * 10 + 50
        })
        print("Используются тестовые данные")
    
    return df


def get_metrics():
    try:
        query = '''
        from(bucket: "mydb")
          |> range(start: -30d)
          |> filter(fn: (r) => r._measurement == "sensor_data_id10_shift5_new")
          |> filter(fn: (r) => r._field == "xgb" or r._field == "mlp" or r._field == "sgd")
          |> group(columns: ["_field"])
          |> first()
        '''

        tables = query_api.query(query, org=org)
        metrics = {}

        for table in tables:
            for record in table.records:
                model_name = record.values.get("_field")
                mae = record.values.get("mae")
                r2 = record.values.get("r2")

                if model_name and mae is not None and r2 is not None:
                    metrics[model_name] = {
                        'MAE': float(mae),
                        'R2': float(r2)
                    }

        print("Metrics data:", metrics)
        return metrics

    except Exception as e:
        print(f"Ошибка: {e}")
        return {}

# Функция для генерации JSON для столбчатого графика
def bar_graph_JSON():
    # Получение данных метрик
    data_metrics_dict = get_metrics()
    
    # Если словарь пуст, возвращаем пустой график
    if not data_metrics_dict:
        print("Нет данных метрик для построения графика")
        # Создаем пустой график с сообщением
        fig = go.Figure()
        fig.update_layout(
            title='Нет данных метрик для отображения',
            xaxis_title='Модели',
            yaxis_title='Значения',
            width=600,
            height=500
        )
        # Добавляем текстовое сообщение
        fig.add_annotation(
            text="Метрики моделей не найдены",
            xref="paper", yref="paper",
            x=0.5, y=0.5,
            showarrow=False,
            font=dict(size=16)
        )
        graph_metrics_JSON = json.dumps(fig, cls=PlotlyJSONEncoder)
        return graph_metrics_JSON

    # Преобразуем словарь в DataFrame
    data_metrics = pd.DataFrame(data_metrics_dict)
    print("Data metrics for graph:", data_metrics)

    # Создаем данные в формате для Plotly
    models = data_metrics.columns.tolist()
    
    # Проверяем наличие ключей в данных
    if 'MAE' in data_metrics.index:
        mae_values = data_metrics.loc['MAE'].values.tolist()
    else:
        mae_values = [0] * len(models)
        
    if 'R2' in data_metrics.index:
        r2_values = data_metrics.loc['R2'].values.tolist()
    else:
        r2_values = [0] * len(models)

    print(f"Models: {models}")
    print(f"MAE values: {mae_values}")
    print(f"R2 values: {r2_values}")

    # Создание столбчатого графика с группировкой и двумя осями Y
    fig = go.Figure()

    # Добавляем столбцы для MAE (левая ось Y)
    fig.add_trace(go.Bar(
        name='MAE',
        x=models,
        y=mae_values,
        marker_color='blue'
    ))

    # Добавляем столбцы для R2 (правая ось Y)
    fig.add_trace(go.Bar(
        name='R2',
        x=models,
        y=r2_values,
        marker_color='red',
        yaxis='y2'  # Указываем вторую ось Y
    ))

    # Обновление макета с двумя осями Y
    fig.update_layout(
        title='Comparison of MAE and R2 metrics across models',
        xaxis_title='Models',
        yaxis=dict(
            title='MAE Values',
            side='left'
        ),
        yaxis2=dict(
            title='R2 Values',
            overlaying='y',
            side='right',
        ),
        barmode='group',
        showlegend=True,
        width=600,
        height=500
    )

    # Преобразование графика в формат JSON
    graph_metrics_JSON = json.dumps(fig, cls=PlotlyJSONEncoder)

    return graph_metrics_JSON

def prepare_traces(df):
    """
    Подготовим список трасс в формате, удобном для plotly.js на фронтенде.
    Вернём JSON-строку с массивом трасс.
    """
    # Убедимся, что столбцы корректны
    if 'time' not in df.columns or 'field' not in df.columns or 'value' not in df.columns:
        raise ValueError("DataFrame должен содержать столбцы 'time','field','value'")

    # Сортировка по времени (на случай неупорядоченных данных)
    df = df.sort_values('time')

    traces = []
    # Определим порядок линий (если нужно)
    fields_order = ['sensordata', 'mlp', 'sgd', 'xgb']
    # Соберём для каждого поля x (в ISO) и y
    grouped = df.groupby('field')
    for field in fields_order:
        if field in grouped.groups:
            g = grouped.get_group(field)
            # times как ISO строки (Plotly на клиенте корректно интерпретирует ISO)
            x = g['time'].dt.strftime('%Y-%m-%dT%H:%M:%S%z').tolist()
            y = g['value'].astype(float).tolist()
            traces.append({
                "x": x,
                "y": y,
                "mode": "lines+markers",
                "name": field
            })
        else:
            # если поле отсутствует - пропускаем (но можно добавить пустую линию)
            pass

    # Доп. метаданные (пригодится для layout)
    return traces

@app.route('/')
@app.route('/')
def index():
    df = get_dataframe_from_influx_fallback()
    traces = prepare_traces(df)

    # Получаем данные метрик для таблицы
    metrics_dict = get_metrics()
    
    # Создаем DataFrame для таблицы (даже если метрики пустые)
    if metrics_dict:
        metrics_df = pd.DataFrame(metrics_dict)
    else:
        # Создаем пустой DataFrame с правильной структурой
        metrics_df = pd.DataFrame(columns=['xgb', 'mlp', 'sgd'], index=['MAE', 'R2'])

    print("Metrics DataFrame:")
    print(metrics_df)

    # Получаем JSON для графика метрик
    metrics_graph_json = bar_graph_JSON()

    # Преобразуем в JSON для вставки в шаблон
    traces_json = json.dumps(traces, cls=PlotlyJSONEncoder)

    return render_template('index1.html',
                           traces_json=Markup(traces_json),
                           metrics_graph_json=Markup(metrics_graph_json),
                           data_metrics=metrics_df,
                           columns_names=metrics_df.columns.tolist())

if __name__ == '__main__':
    # Запуск локально в режиме отладки
    app.run(host='127.0.0.1', port=5000, debug=True)