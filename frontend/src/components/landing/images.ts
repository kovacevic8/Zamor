/**
 * The website's pictures (`public/img/site`, from the design handoff `design/zamor-handoff`) and the
 * real app screenshots (`public/img/app`, `npm run make:screenshots`), with their pixel sizes for
 * `next/image`. None of the site pictures is a photograph yet. The step pictures 03, 05 and 06 and the card pictures
 * 13 to 16, 18 and 19 are illustrations drawn by `scripts/make-site-pictures.py`.
 */
export const IMAGES = {
  "01-hero": { src: "/img/site/01-hero.jpg", width: 2880, height: 1620 },
  "02-court": { src: "/img/site/02-court.jpg", width: 2400, height: 1600 },
  "03-how-describe": { src: "/img/site/art/03-how-describe.jpg", width: 1160, height: 1380 },
  "04-how-review": { src: "/img/site/04-how-review.jpg", width: 1160, height: 1380 },
  "05-how-estimate": { src: "/img/site/art/05-how-estimate.jpg", width: 1160, height: 1380 },
  "06-how-compare": { src: "/img/site/art/06-how-compare.jpg", width: 1160, height: 1380 },
  "07-backdrop-body": { src: "/img/site/07-backdrop-body.jpg", width: 2800, height: 1440 },
  "08-backdrop-decode": { src: "/img/site/08-backdrop-decode.jpg", width: 2800, height: 1440 },
  "09-backdrop-voice": { src: "/img/site/09-backdrop-voice.jpg", width: 2800, height: 1440 },
  "10-backdrop-heatmap": { src: "/img/site/10-backdrop-heatmap.jpg", width: 2800, height: 1440 },
  "11-backdrop-simple-detailed": { src: "/img/site/11-backdrop-simple-detailed.jpg", width: 2400, height: 1500 },
  "12-backdrop-good-fit": { src: "/img/site/12-backdrop-good-fit.jpg", width: 2400, height: 1500 },
  "13-card-logging": { src: "/img/site/art/13-card-logging.jpg", width: 1320, height: 1140 },
  "14-card-load": { src: "/img/site/art/14-card-load.jpg", width: 1320, height: 1140 },
  "15-card-trends": { src: "/img/site/art/15-card-trends.jpg", width: 1320, height: 1140 },
  "16-card-checkins": { src: "/img/site/art/16-card-checkins.jpg", width: 1320, height: 1140 },
  "17-card-tennis": { src: "/img/site/17-card-tennis.jpg", width: 1320, height: 1140 },
  "18-card-ask": { src: "/img/site/art/18-card-ask.jpg", width: 1320, height: 1140 },
  "19-card-sharing": { src: "/img/site/art/19-card-sharing.jpg", width: 1320, height: 1140 },
  "20-round-1": { src: "/img/site/20-round-1.jpg", width: 160, height: 160 },
  "20-round-2": { src: "/img/site/20-round-2.jpg", width: 160, height: 160 },
  "20-round-3": { src: "/img/site/20-round-3.jpg", width: 160, height: 160 },
  "20-round-4": { src: "/img/site/20-round-4.jpg", width: 160, height: 160 },
  "ask": { src: "/img/app/ask.jpg", width: 780, height: 1688 },
  "body": { src: "/img/app/body.jpg", width: 780, height: 1688 },
  "checkin": { src: "/img/app/checkin.jpg", width: 780, height: 1688 },
  "detailed": { src: "/img/app/detailed.jpg", width: 780, height: 1688 },
  "history": { src: "/img/app/history.jpg", width: 780, height: 1688 },
  "review": { src: "/img/app/review.jpg", width: 780, height: 1688 },
  "session": { src: "/img/app/session.jpg", width: 780, height: 1688 },
  "sharing": { src: "/img/app/sharing.jpg", width: 780, height: 1688 },
  "simple": { src: "/img/app/simple.jpg", width: 780, height: 1688 },
  "today": { src: "/img/app/today.jpg", width: 780, height: 1688 },
  "trends": { src: "/img/app/trends.jpg", width: 780, height: 1688 },
  "voice": { src: "/img/app/voice.jpg", width: 780, height: 1688 },
} as const;

export type ImageKey = keyof typeof IMAGES;
