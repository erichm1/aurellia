import { describe, expect, it } from "vitest";
import { clock, fileName, videoSize } from "../src/game/cam";

describe("the cam", () => {
  it("makes videos of an even size in the shape of the view", () => {
    expect(videoSize(1001, 701)).toEqual([1002, 702]);
    expect(videoSize(3840, 2160)).toEqual([1920, 1080]);
    expect(videoSize(0, 0)).toEqual([2, 2]);
  });

  it("names the file after who and when, without signs that files cannot have", () => {
    expect(fileName('Imor: "gutzy"', new Date(2027, 0, 5, 9, 7, 3), "video/mp4;codecs=avc1")).toBe("Aurellia Imor gutzy 2027-01-05 09.07.03.mp4");
    expect(fileName("Ana", new Date(2027, 10, 15, 19, 7, 3), "video/webm")).toBe("Aurellia Ana 2027-11-15 19.07.03.webm");
  });

  it("tells the time", () => {
    expect([clock(0), clock(65_400), clock(3_725_000)]).toEqual(["0:00", "1:05", "1:02:05"]);
  });
});
