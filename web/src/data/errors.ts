export class StaticDemoError extends Error {
  readonly code = "static-demo";

  constructor() {
    super(
      "This preview replays a saved benchmark. Start the local app with make app to score new recordings.",
    );
    this.name = "StaticDemoError";
  }
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}
