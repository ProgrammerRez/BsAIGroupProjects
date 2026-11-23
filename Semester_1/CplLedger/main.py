from logger.logger import main_logger as log
from synthetic_data.data_generator import parse_args, generate_telemetry_data
from pipeline import ETLPipeline 

if __name__ == "__main__":
    log.info("Generating Synthetic Data....")

    arg = parse_args()
    generate_telemetry_data(num_readings=arg.rows, seed=arg.seed)
    
    pipeline = ETLPipeline()
    print(pipeline.run(
        sensor_path="./data/raw/sensors_metadata.csv",
        telemetry_path="./data/raw/telemetry_readings.csv"
    ))

