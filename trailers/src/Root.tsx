import type React from 'react';
import {Composition, Folder, Still} from 'remotion';
import {DeathrunClimaxScene} from './trailers/deathrun/DeathrunClimaxScene';
import {DeathrunGauntletScene} from './trailers/deathrun/DeathrunGauntletScene';
import {DeathrunHookScene} from './trailers/deathrun/DeathrunHookScene';
import {DeathrunLokiTrapScene} from './trailers/deathrun/DeathrunLokiTrapScene';
import {DeathrunThumbnail} from './trailers/deathrun/DeathrunThumbnail';
import {DeathrunTrailer} from './trailers/deathrun/DeathrunTrailer';
import {FloodBattleScene} from './trailers/flood/FloodBattleScene';
import {FloodBuildScene} from './trailers/flood/FloodBuildScene';
import {FloodClimaxScene} from './trailers/flood/FloodClimaxScene';
import {FloodHookScene} from './trailers/flood/FloodHookScene';
import {FloodThumbnail} from './trailers/flood/FloodThumbnail';
import {FloodTrailer} from './trailers/flood/FloodTrailer';
import {PropHuntClimaxScene} from './trailers/prophunt/PropHuntClimaxScene';
import {PropHuntDisguiseScene} from './trailers/prophunt/PropHuntDisguiseScene';
import {PropHuntEscapeScene} from './trailers/prophunt/PropHuntEscapeScene';
import {PropHuntHookScene} from './trailers/prophunt/PropHuntHookScene';
import {PropHuntThumbnail} from './trailers/prophunt/PropHuntThumbnail';
import {PropHuntTrailer} from './trailers/prophunt/PropHuntTrailer';
import {PartySuiteTrailer} from './trailers/suite/PartySuiteTrailer';
import {SuiteActDeathrunScene} from './trailers/suite/SuiteActDeathrunScene';
import {SuiteActFloodScene} from './trailers/suite/SuiteActFloodScene';
import {SuiteActPropHuntScene} from './trailers/suite/SuiteActPropHuntScene';
import {SuiteActTttScene} from './trailers/suite/SuiteActTttScene';
import {SuiteColdOpenScene} from './trailers/suite/SuiteColdOpenScene';
import {SuiteCrownFinaleScene} from './trailers/suite/SuiteCrownFinaleScene';
import {SuiteThumbnail} from './trailers/suite/SuiteThumbnail';
import {TttClimaxScene} from './trailers/ttt/TttClimaxScene';
import {TttHookScene} from './trailers/ttt/TttHookScene';
import {TttInvestigationScene} from './trailers/ttt/TttInvestigationScene';
import {TttRolesScene} from './trailers/ttt/TttRolesScene';
import {TttThumbnail} from './trailers/ttt/TttThumbnail';
import {TttTrailer} from './trailers/ttt/TttTrailer';

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Folder name="Trailers">
        <Composition
          id="PartySuiteTrailer"
          component={PartySuiteTrailer}
          durationInFrames={1140}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="PropHuntTrailer"
          component={PropHuntTrailer}
          durationInFrames={720}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="TttTrailer"
          component={TttTrailer}
          durationInFrames={630}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="FloodTrailer"
          component={FloodTrailer}
          durationInFrames={540}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="DeathrunTrailer"
          component={DeathrunTrailer}
          durationInFrames={660}
          fps={30}
          width={1920}
          height={1080}
        />
      </Folder>

      <Folder name="Scenes-Suite">
        <Composition
          id="SuiteColdOpenScene"
          component={SuiteColdOpenScene}
          durationInFrames={150}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="SuiteActPropHuntScene"
          component={SuiteActPropHuntScene}
          durationInFrames={180}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="SuiteActTttScene"
          component={SuiteActTttScene}
          durationInFrames={180}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="SuiteActFloodScene"
          component={SuiteActFloodScene}
          durationInFrames={180}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="SuiteActDeathrunScene"
          component={SuiteActDeathrunScene}
          durationInFrames={180}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="SuiteCrownFinaleScene"
          component={SuiteCrownFinaleScene}
          durationInFrames={258}
          fps={30}
          width={1920}
          height={1080}
        />
      </Folder>

      <Folder name="Scenes-PropHunt">
        <Composition
          id="PropHuntHookScene"
          component={PropHuntHookScene}
          durationInFrames={124}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="PropHuntDisguiseScene"
          component={PropHuntDisguiseScene}
          durationInFrames={152}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="PropHuntEscapeScene"
          component={PropHuntEscapeScene}
          durationInFrames={166}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="PropHuntClimaxScene"
          component={PropHuntClimaxScene}
          durationInFrames={134}
          fps={30}
          width={1920}
          height={1080}
        />
      </Folder>

      <Folder name="Scenes-TTT">
        <Composition
          id="TttHookScene"
          component={TttHookScene}
          durationInFrames={100}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="TttRolesScene"
          component={TttRolesScene}
          durationInFrames={154}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="TttInvestigationScene"
          component={TttInvestigationScene}
          durationInFrames={154}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="TttClimaxScene"
          component={TttClimaxScene}
          durationInFrames={164}
          fps={30}
          width={1920}
          height={1080}
        />
      </Folder>

      <Folder name="Scenes-Flood">
        <Composition
          id="FloodHookScene"
          component={FloodHookScene}
          durationInFrames={102}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="FloodBuildScene"
          component={FloodBuildScene}
          durationInFrames={130}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="FloodBattleScene"
          component={FloodBattleScene}
          durationInFrames={115}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="FloodClimaxScene"
          component={FloodClimaxScene}
          durationInFrames={138}
          fps={30}
          width={1920}
          height={1080}
        />
      </Folder>

      <Folder name="Scenes-Deathrun">
        <Composition
          id="DeathrunHookScene"
          component={DeathrunHookScene}
          durationInFrames={135}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="DeathrunGauntletScene"
          component={DeathrunGauntletScene}
          durationInFrames={155}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="DeathrunLokiTrapScene"
          component={DeathrunLokiTrapScene}
          durationInFrames={132}
          fps={30}
          width={1920}
          height={1080}
        />
        <Composition
          id="DeathrunClimaxScene"
          component={DeathrunClimaxScene}
          durationInFrames={140}
          fps={30}
          width={1920}
          height={1080}
        />
      </Folder>

      <Folder name="Thumbnails">
        <Still
          id="SuitePoster"
          component={SuiteThumbnail}
          width={1920}
          height={1080}
        />
        <Still
          id="PropHuntPoster"
          component={PropHuntThumbnail}
          width={1920}
          height={1080}
        />
        <Still
          id="TttPoster"
          component={TttThumbnail}
          width={1920}
          height={1080}
        />
        <Still
          id="FloodPoster"
          component={FloodThumbnail}
          width={1920}
          height={1080}
        />
        <Still
          id="DeathrunPoster"
          component={DeathrunThumbnail}
          width={1920}
          height={1080}
        />
      </Folder>
    </>
  );
};
