FROM public.ecr.aws/lambda/python:3.12

COPY requirements-lambda.txt .
RUN pip install --no-cache-dir -r requirements-lambda.txt

COPY src/pdf_pipeline ./pdf_pipeline

CMD ["pdf_pipeline.lambda_handler.handler"]
